from datetime import date
from pathlib import Path
from typing import Any

import pytest

from jobfinder.dominio import formulario as f
from jobfinder.dominio.erros import EntradaInvalida
from jobfinder.dominio.perfil import validar_perfil
from jobfinder.infra.arquivos import ler_yaml
from jobfinder.infra.repositorio_pessoas import RepositorioPessoasArquivos
from jobfinder.servicos import pessoas, setup

MODELO = ler_yaml(Path(__file__).parents[2] / "modelos" / "perfil-modelo.yml") or {}
HOJE = date(2026, 12, 15)

VALORES: dict[str, Any] = {
    "cargos_desejados": ["assistente administrativo", "estagiário de RH"],
    "preferencias.regimes_aceitos": ["estagio"],
    "preferencias.modalidades_aceitas": ["hibrido", "presencial"],
    "preferencias.cidades_aceitas": ["São Paulo", "Osasco"],
    "preferencias.niveis": ["estagio"],
    "localizacao.cidade": "São Paulo",
    "localizacao.estado": "SP",
    "disponibilidade.aceita_turno": False,
    "salario_minimo": 1200,
    "escolaridade.nivel": "superior_cursando",
    "escolaridade.curso": "Administração",
    "idiomas": [{"idioma": "Inglês", "nivel": "intermediario"}],
}


def preencher(**trocas: str) -> str:
    texto = f.renderizar("Ana", VALORES)
    for antigo, novo in trocas.items():
        assert antigo in texto
        texto = texto.replace(antigo, novo)
    return texto


def test_rotulos_nao_tem_dois_pontos() -> None:
    assert all(":" not in c.rotulo for c in f.campos())
    assert [p.numero for p in f.PERGUNTAS] == list(range(1, 13))


def test_ida_e_volta_preserva_as_respostas() -> None:
    respostas = f.ler_formulario(f.renderizar("Ana", VALORES))
    assert respostas.valores == VALORES
    assert respostas.livre == ""


def test_perfil_montado_passa_na_validacao() -> None:
    perfil = f.aplicar_no_perfil(MODELO, f.ler_formulario(f.renderizar("Ana", VALORES)))
    perfil["nome"] = "Ana"
    assert validar_perfil(perfil).ok
    assert perfil["localizacao"]["fuso"] == "America/Sao_Paulo"
    assert perfil["escolaridade"]["instituicao"] == ""  # em branco no formulário = vazio no perfil
    assert perfil["disponibilidade"]["aceita_fim_de_semana"] is None


def test_formas_de_responder_que_a_pessoa_usa() -> None:
    texto = preencher(
        **{
            "- [X] Estágio (para quem": "[x] Estágio (para quem",
            "- [ ] CLT (carteira assinada)": "- [ x ] clt",
            "em reais por mês: 1200": "em reais por mês: R$ 1.500,00",
            "Inglês - intermediário": "inglês intermediário; Espanhol (básico)",
            "Estado (sigla, por exemplo SP) (*): SP": "estado (sigla, por exemplo sp): São Paulo",
            "## 8. Experiências que não estão no currículo\n": (
                "## 8. Experiências que não estão no currículo\n\nFiz curso de Excel em 2024.\n- Sei Canva.\n"
            ),
        }
    )
    valores = f.ler_formulario(texto)
    assert valores.valores["preferencias.regimes_aceitos"] == ["CLT", "estagio"]
    assert valores.valores["salario_minimo"] == 1500
    assert valores.valores["localizacao.estado"] == "SP"
    assert valores.valores["idiomas"] == [
        {"idioma": "Inglês", "nivel": "intermediario"},
        {"idioma": "Espanhol", "nivel": "basico"},
    ]
    assert valores.livre == "Fiz curso de Excel em 2024.\n- Sei Canva."


def test_nenhum_vira_lista_vazia() -> None:
    texto = preencher(**{"com o nível: Inglês - intermediário": "com o nível: nenhum"})
    assert f.ler_formulario(texto).valores["idiomas"] == []


@pytest.mark.parametrize(
    ("trocas", "mensagem"),
    [
        (
            {"- [X] Faculdade em andamento": "- [ ] Faculdade em andamento"},
            "falta responder 'Sua escolaridade",
        ),
        ({"- [ ] Curso técnico": "- [X] Curso técnico"}, "marque só uma opção"),
        ({"- [ ] Pleno (experiência média)": "- [X] Gerente"}, "opção não reconhecida"),
        ({"Cidade onde você mora (*)": "Cidade atual"}, "campo não reconhecido"),
        ({"Curso (se tiver): Administração": "Administração"}, "linha não entendida"),
        ({"em reais por mês: 1200": "em reais por mês: a combinar"}, "só o número"),
        ({"Inglês - intermediário": "Inglês"}, "Inglês - básico"),
        ({"Estado (sigla, por exemplo SP) (*): SP": "Estado (sigla, por exemplo SP) (*): XX"}, "estado não"),
        ({"## 4. Nível da vaga": "## 13. Nível da vaga"}, "Pergunta desconhecida"),
        ({"### Níveis de vaga que fazem": "### Outro título que fazem"}, "título de opções"),
        ({"### Sua escolaridade (*)\n": ""}, "opção fora do lugar"),
    ],
)
def test_problemas_sao_mostrados(trocas: dict[str, str], mensagem: str) -> None:
    with pytest.raises(EntradaInvalida, match=mensagem.replace("(", r"\(")):
        f.ler_formulario(preencher(**trocas))


def test_varios_problemas_de_uma_vez() -> None:
    with pytest.raises(EntradaInvalida) as erro:
        f.ler_formulario("# Formulário\n")
    assert str(erro.value).count("falta responder") == 7


def test_dados_do_curriculo() -> None:
    texto = (
        "Maria Souza\nJaboatão dos Guararapes - PE | maria@exemplo.com | (81) 98888-7777\n"
        "linkedin.com/in/maria-souza\nExcel - TI"
    )
    assert f.dados_do_curriculo(texto) == {
        "contato.email": "maria@exemplo.com",
        "contato.linkedin": "linkedin.com/in/maria-souza",
        "contato.telefone": "(81) 98888-7777",
        "localizacao.cidade": "Jaboatão dos Guararapes",
        "localizacao.estado": "PE",
    }
    assert f.dados_do_curriculo("sem nada") == {}


def test_dados_do_curriculo_escolaridade_e_idiomas() -> None:
    texto = (
        "# Caio\n\n## Formação\n\n"
        "- Engenharia da Computação, Universidade Federal X (UFX), concluído em 2025.\n\n"
        "## Idiomas\n\n- Português: nativo.\n- Inglês: intermediário.\n- Espanhol básico\n\n"
        "## Cursos\n- Excel\n"
    )
    assert f.dados_do_curriculo(texto) == {
        "escolaridade.nivel": "superior",
        "escolaridade.curso": "Engenharia da Computação",
        "escolaridade.instituicao": "Universidade Federal X (UFX)",
        "escolaridade.conclusao": "2025",
        "idiomas": [
            {"idioma": "Inglês", "nivel": "intermediario"},
            {"idioma": "Espanhol", "nivel": "basico"},
        ],
    }


def test_dados_do_curriculo_com_travessao_e_conclusao_prevista() -> None:
    """Formato comum de currículo feito no Word: travessão em vez de hífen, "Conclusão prevista"
    e o nível do idioma colado ao nome. Antes, a cidade vinha de "Escola-PA" dos cursos."""
    texto = (
        "Ana Ficticia\nBelém – PA  |  (91) 99999-0000\nRESUMO PROFISSIONAL\nTexto.\n"
        "FORMAÇÃO ACADÊMICA\n"
        "Bacharelado em Arquivologia – Universidade Federal X (UFX). Conclusão prevista: dezembro/2029.\n"
        "CURSOS\nAuxiliar Administrativo – Escola-PA, 1.000 h.\n"
        "IDIOMAS\nInglês avançado – Escola de Idiomas Z.\n"
    )
    dados = f.dados_do_curriculo(texto)
    assert (dados["localizacao.cidade"], dados["localizacao.estado"]) == ("Belém", "PA")
    assert dados["escolaridade.nivel"] == "superior_cursando"
    assert dados["escolaridade.curso"] == "Arquivologia"
    assert dados["escolaridade.instituicao"] == "Universidade Federal X (UFX)"
    assert dados["escolaridade.conclusao"] == "2029"
    assert dados["idiomas"] == [{"idioma": "Inglês", "nivel": "avancado"}]


@pytest.mark.parametrize(
    ("linha", "nivel"),
    [
        ("Administração - Faculdade Y - cursando, previsão 2027", "superior_cursando"),
        ("Técnico em Enfermagem - Escola Z - concluído em 2020", "tecnico"),
        ("Ensino médio completo - Escola Estadual W", "medio"),
        ("MBA em Gestão - Faculdade Y - concluído em 2022", "pos"),
        ("Pedagogia - Faculdade Y - 2020", ""),  # sem dizer se terminou: a pessoa preenche
    ],
)
def test_nivel_da_formacao_so_quando_esta_claro(linha: str, nivel: str) -> None:
    valores = f.dados_do_curriculo(f"FORMAÇÃO\n{linha}\nEXPERIÊNCIA\nLoja")
    assert valores.get("escolaridade.nivel", "") == nivel


def test_habilidades_so_aceitam_as_listas_do_perfilador() -> None:
    perfil = f.aplicar_habilidades({"nome": "Ana"}, {"palavras_chave": ["Excel"], "pendencias": None})
    assert perfil == {"nome": "Ana", "palavras_chave": ["Excel"], "pendencias": []}
    with pytest.raises(EntradaInvalida, match="só pode ter"):
        f.aplicar_habilidades({}, {"salario_minimo": 5000})
    with pytest.raises(EntradaInvalida, match="lista de textos"):
        f.aplicar_habilidades({}, {"palavras_chave": "Excel"})


def test_valores_do_perfil_ignora_vazios() -> None:
    perfil: dict[str, Any] = {
        "cargos_desejados": [],
        "localizacao": {"cidade": "Recife"},
        "salario_minimo": None,
    }
    assert f.valores_do_perfil(perfil) == {"localizacao.cidade": "Recife"}


class TestServico:
    @pytest.fixture
    def repo(self, tmp_path: Path) -> RepositorioPessoasArquivos:
        return RepositorioPessoasArquivos(tmp_path)

    def test_fluxo_completo(self, repo: RepositorioPessoasArquivos) -> None:
        pessoa, _ = pessoas.cadastrar(repo, "Ana Lima", HOJE)
        (pessoa.pasta / "entrada" / "cv.md").write_text("Ana Lima\nOsasco - SP | ana@exemplo.com", "utf-8")
        with pytest.raises(EntradaInvalida, match="Rode primeiro"):
            setup.gravar_preferencias(repo, pessoa, MODELO, HOJE)

        assert setup.gerar_formulario(repo, pessoa) == "entrada/formulario.md"
        texto = repo.ler_texto(pessoa, "entrada/formulario.md") or ""
        assert "E-mail: ana@exemplo.com" in texto
        assert "Cidade onde você mora (*): Osasco" in texto
        assert pessoas.etapa_de(repo, pessoa).startswith("formulário gerado")
        with pytest.raises(EntradaInvalida, match="já respondeu"):
            setup.gerar_formulario(repo, pessoa)
        with pytest.raises(EntradaInvalida, match="falta responder"):
            setup.gravar_preferencias(repo, pessoa, MODELO, HOJE)
        assert not repo.existe(pessoa, "perfil.yml")  # com erro, nada é gravado

        respondido = f.renderizar(pessoa.nome, VALORES).replace(
            "Pode usar várias linhas.\n", "Pode usar várias linhas.\n\nFiz curso de Excel em 2024.\n"
        )
        repo.gravar_texto(pessoa, "entrada/formulario.md", respondido)
        resultado = setup.gravar_preferencias(repo, pessoa, MODELO, HOJE)
        assert resultado.validacao.ok and resultado.respostas_gravadas and not resultado.usou_habilidades
        perfil = repo.ler_perfil(pessoa) or {}
        assert perfil["nome"] == "Ana Lima"
        assert perfil["preferencias"]["regimes_aceitos"] == ["estagio"]
        respostas = repo.ler_texto(pessoa, "entrada/respostas.md") or ""
        assert "## 2026-12-15, formulário do setup, pergunta 8" in respostas
        assert pessoas.etapa_de(repo, pessoa).startswith("preferências gravadas")

        # o perfilador grava as habilidades; rodar de novo junta tudo sem duplicar a resposta
        repo.gravar_texto(pessoa, "entrada/habilidades.yml", "palavras_chave: [Excel]\n")
        resultado = setup.gravar_preferencias(repo, pessoa, MODELO, HOJE)
        assert resultado.usou_habilidades and not resultado.respostas_gravadas
        assert (repo.ler_perfil(pessoa) or {})["palavras_chave"] == ["Excel"]
        assert (repo.ler_texto(pessoa, "entrada/respostas.md") or "").count("curso de Excel") == 1

        # gerar de novo traz o que o perfil já tem
        setup.gerar_formulario(repo, pessoa, refazer=True)
        assert f.ler_formulario(repo.ler_texto(pessoa, "entrada/formulario.md") or "").valores == {
            **VALORES,
            "contato.email": "ana@exemplo.com",
        }

    def test_perfil_com_erro_nao_e_gravado(self, repo: RepositorioPessoasArquivos) -> None:
        pessoa, _ = pessoas.cadastrar(repo, "Ana Lima", HOJE)
        repo.gravar_texto(pessoa, "entrada/formulario.md", f.renderizar(pessoa.nome, VALORES))
        repo.gravar_perfil(pessoa, {**MODELO, "palavras_chave": "Excel"})
        with pytest.raises(EntradaInvalida, match="nada foi gravado"):
            setup.gravar_preferencias(repo, pessoa, {}, HOJE)

    def test_curriculo_em_docx_ja_convertido(self, repo: RepositorioPessoasArquivos) -> None:
        pessoa, _ = pessoas.cadastrar(repo, "Ana Lima", HOJE)
        repo.gravar_texto(pessoa, "entrada/curriculo.txt", "Belém - PA")
        setup.gerar_formulario(repo, pessoa)
        assert "Estado (sigla, por exemplo SP) (*): PA" in (
            repo.ler_texto(pessoa, "entrada/formulario.md") or ""
        )
