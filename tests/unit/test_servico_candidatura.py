"""Casos de uso da candidatura: preparar, conferir, confirmar e gerar o DOCX (pasta temporária, sem IA)."""

import json
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import pytest

from jobfinder.dominio.candidatura import DadosDaCandidatura
from jobfinder.dominio.conferencia import ProblemaPortugues
from jobfinder.dominio.curriculo_md import Bloco
from jobfinder.dominio.erros import CorretorIndisponivel, EntradaInvalida
from jobfinder.dominio.nota import nome_do_arquivo
from jobfinder.dominio.pessoa import Pessoa
from jobfinder.infra.arquivos import gravar_yaml
from jobfinder.infra.repositorio_pessoas import RepositorioPessoasArquivos
from jobfinder.servicos import acompanhamento, candidatura, filtro
from tests.conftest import ArmazemEmMemoria
from tests.unit.test_nota import HOJE, PERFIL, VAGA, dados_ia

CODIGO = nome_do_arquivo("gupy:1")
BASE = "# Ana Lima\n\n## Ferramentas\n- Excel intermediário e Word\n"
CURRICULO = "# Ana Lima\n\n## Ferramentas\n- Excel intermediário e Word\n"
MENSAGEM = "Assunto: Candidatura para Estágio administrativo\n\nOlá, Empresa Boa!\n\nAna Lima"


@dataclass
class CorretorFalso:
    problemas: list[ProblemaPortugues] = field(default_factory=list)
    erro: str = ""
    textos: list[str] = field(default_factory=list)

    def verificar(self, texto: str) -> list[ProblemaPortugues]:
        if self.erro:
            raise CorretorIndisponivel(self.erro)
        self.textos.append(texto)
        return list(self.problemas)


@dataclass
class CorretorDeAcento(CorretorFalso):
    """Acha "experiencia" sem acento (uma só sugestão: o script corrige sozinho)."""

    def verificar(self, texto: str) -> list[ProblemaPortugues]:
        if "experiencia" not in texto:
            return []
        return [ProblemaPortugues("X", "TYPOS", "Erro de ortografia.", "experiencia", ("experiência",))]


@dataclass
class EscritorFalso:
    gravados: list[tuple[Path, str, int]] = field(default_factory=list)

    def __call__(self, blocos: Sequence[Bloco], destino: Path, titulo: str) -> None:
        self.gravados.append((destino, titulo, len(blocos)))


@pytest.fixture
def ambiente(tmp_path: Path) -> tuple[RepositorioPessoasArquivos, Pessoa, ArmazemEmMemoria]:
    repo = RepositorioPessoasArquivos(tmp_path)
    pessoa = repo.criar("ana-lima", "Ana Lima", HOJE)
    gravar_yaml(pessoa.pasta / "perfil.yml", {**PERFIL, "nome": "Ana Lima"})
    (pessoa.pasta / "curriculo-base.md").write_text(BASE, encoding="utf-8")
    outra = VAGA.__class__(
        **{**VAGA.para_dict(), "id": "gupy:2", "link": "https://x/2", "titulo": "Estágio RH"}
    )
    armazem = ArmazemEmMemoria(brutos={"gupy": [VAGA, outra]})
    armazem.avaliacoes = {
        CODIGO: dados_ia(),
        nome_do_arquivo("gupy:2"): dados_ia(
            vaga="gupy:2", requisitos=[{"nome": "SAP", "obrigatorio": True, "situacao": "incerto"}]
        ),
    }
    return repo, pessoa, armazem


def preparar(
    ambiente: tuple[RepositorioPessoasArquivos, Pessoa, ArmazemEmMemoria],
    alvo: str = CODIGO,
    *,
    forcar: bool = False,
) -> DadosDaCandidatura:
    repo, pessoa, armazem = ambiente
    notas = filtro.notas_atuais(armazem, PERFIL, HOJE)
    return candidatura.preparar(
        repo, pessoa, armazem, notas, perfil=PERFIL, respondidos={}, alvo=alvo, hoje=HOJE, forcar=forcar
    )


def test_notas_atuais_nao_gravam_nada(
    ambiente: tuple[RepositorioPessoasArquivos, Pessoa, ArmazemEmMemoria],
) -> None:
    _, _, armazem = ambiente
    notas = filtro.notas_atuais(armazem, PERFIL, HOJE)
    assert {n.vaga.id: n.boa for n in notas} == {"gupy:1": True, "gupy:2": False}
    assert armazem.lista == [] and armazem.perguntas == ""


def test_preparar(ambiente: tuple[RepositorioPessoasArquivos, Pessoa, ArmazemEmMemoria]) -> None:
    repo, pessoa, armazem = ambiente
    notas = filtro.notas_atuais(armazem, PERFIL, HOJE)
    lista = candidatura.vagas_para_candidatura(repo, pessoa, notas)
    assert [(v.codigo, v.pasta) for v in lista] == [(CODIGO, "")]

    dados = preparar(ambiente)
    pasta = pessoa.pasta / "candidaturas" / dados.pasta
    assert dados.pasta == f"empresa-boa-estagio-administrativo-{CODIGO}"
    assert "Excel intermediário" in (pasta / "vaga.md").read_text(encoding="utf-8")
    assert json.loads((pasta / "vaga.json").read_text(encoding="utf-8"))["codigo"] == CODIGO
    assert candidatura.vagas_para_candidatura(repo, pessoa, notas)[0].pasta == dados.pasta

    # preparar de novo pelo link mantém a pasta e não apaga o que o redator escreveu
    (pasta / "curriculo.md").write_text("texto", encoding="utf-8")
    (pessoa.pasta / "candidaturas" / dados.pasta).rename(
        pessoa.pasta / "candidaturas" / f"outro-nome-{CODIGO}"
    )
    de_novo = preparar(ambiente, VAGA.link)
    assert de_novo.pasta == f"outro-nome-{CODIGO}"
    assert (pessoa.pasta / "candidaturas" / de_novo.pasta / "curriculo.md").read_text(
        encoding="utf-8"
    ) == "texto"


def test_preparar_recusa(ambiente: tuple[RepositorioPessoasArquivos, Pessoa, ArmazemEmMemoria]) -> None:
    with pytest.raises(EntradaInvalida, match="Vaga não encontrada"):
        preparar(ambiente, "gupy-nao-existe")
    with pytest.raises(EntradaInvalida, match="sem nota \\(status 'perguntar'\\)"):
        preparar(ambiente, nome_do_arquivo("gupy:2"))
    forcada = preparar(ambiente, nome_do_arquivo("gupy:2"), forcar=True)
    assert forcada.incertos == ("SAP",)
    _, _, armazem = ambiente
    armazem.avaliacoes[CODIGO] = dados_ia(exige={"escolaridade": "pos"})
    with pytest.raises(EntradaInvalida, match="descartada"):
        preparar(ambiente)


def test_conferir_confirmar_e_docx(
    ambiente: tuple[RepositorioPessoasArquivos, Pessoa, ArmazemEmMemoria],
) -> None:
    repo, pessoa, _ = ambiente
    dados = preparar(ambiente)
    pasta = pessoa.pasta / "candidaturas" / dados.pasta
    with pytest.raises(EntradaInvalida, match=r"Falta candidaturas/.*/curriculo\.md"):
        candidatura.conferir(repo, pessoa, CODIGO, CorretorFalso(), HOJE)

    (pasta / "curriculo.md").write_text(CURRICULO + "- SAP\n", encoding="utf-8")
    (pasta / "mensagem.md").write_text(MENSAGEM, encoding="utf-8")
    corretor = CorretorFalso()
    nome, c = candidatura.conferir(repo, pessoa, dados.pasta, corretor, HOJE)
    assert nome == dados.pasta and c.situacao == "confirmar"
    assert corretor.textos[0].startswith("Ana Lima") and "Assunto" in corretor.textos[1]
    assert "- situação: **confirmar**" in (pasta / "conferencia.md").read_text(encoding="utf-8")

    tirados = candidatura.confirmar(
        repo, pessoa, " SAP ", sim=False, detalhes="nunca usei", hoje=HOJE, vaga=CODIGO
    )
    respostas = (pessoa.pasta / "entrada" / "respostas.md").read_text(encoding="utf-8")
    assert (
        f"confirmação de dado do currículo (vaga {CODIGO})" in respostas
        and "- SAP: não. nunca usei" in respostas
    )
    # o script já tirou o item de lista "- SAP"; se o redator puser de volta, a conferência reprova
    assert tirados == 1 and (pasta / "curriculo.md").read_text(encoding="utf-8") == CURRICULO
    (pasta / "curriculo.md").write_text(CURRICULO + "- SAP\n", encoding="utf-8")
    _, c = candidatura.conferir(repo, pessoa, CODIGO, CorretorFalso(), HOJE)
    assert c.situacao == "reprovado" and "SAP" in c.reprovacoes[0]

    escritor = EscritorFalso()
    relativo, avisos = candidatura.gerar_docx(repo, pessoa, CODIGO, escritor)
    assert relativo.endswith("/curriculo.docx") and escritor.gravados[0][1] == "Ana Lima"
    assert avisos == ["a conferência não aprovou o texto (situação: reprovado); veja conferencia.md"]

    (pasta / "curriculo.md").write_text(CURRICULO, encoding="utf-8")
    assert "mudaram depois da conferência" in candidatura.gerar_docx(repo, pessoa, CODIGO, escritor)[1][0]
    _, c = candidatura.conferir(repo, pessoa, CODIGO, CorretorFalso(erro="sem Java"), HOJE)
    assert c.situacao == "incompleto"
    candidatura.confirmar(repo, pessoa, "Word", sim=True, detalhes="", hoje=HOJE)
    _, c = candidatura.conferir(repo, pessoa, CODIGO, CorretorFalso(), HOJE)
    assert c.situacao == "aprovado"
    assert candidatura.gerar_docx(repo, pessoa, CODIGO, escritor)[1] == []
    (pasta / "conferencia.md").unlink()
    assert "ainda não passou" in candidatura.gerar_docx(repo, pessoa, CODIGO, escritor)[1][0]
    (pasta / "curriculo.md").write_text(
        "# Ana\n" + "- texto longo " * 1 + "\n".join("- x " * 60 for _ in range(70)), encoding="utf-8"
    )
    # sem limite de páginas: currículo longo não gera aviso de tamanho
    assert candidatura.gerar_docx(repo, pessoa, CODIGO, escritor)[1] == [
        "o texto ainda não passou pela conferência (python jf.py conferir)"
    ]


def test_achar_e_ler_candidatura(
    ambiente: tuple[RepositorioPessoasArquivos, Pessoa, ArmazemEmMemoria],
) -> None:
    repo, pessoa, _ = ambiente
    with pytest.raises(EntradaInvalida, match="Candidatura não encontrada"):
        candidatura.achar_candidatura(repo, pessoa, CODIGO)
    dados = preparar(ambiente)
    assert candidatura.achar_candidatura(repo, pessoa, f"candidaturas/{dados.pasta}/") == dados.pasta
    (pessoa.pasta / "candidaturas" / f"copia-{CODIGO}").mkdir()
    with pytest.raises(EntradaInvalida, match="Mais de uma"):
        candidatura.achar_candidatura(repo, pessoa, CODIGO)
    (pessoa.pasta / "candidaturas" / f"copia-{CODIGO}").rmdir()
    json_da_vaga = pessoa.pasta / "candidaturas" / dados.pasta / "vaga.json"
    json_da_vaga.write_text("{quebrado", encoding="utf-8")
    with pytest.raises(EntradaInvalida, match="formato errado"):
        candidatura.ler_candidatura(repo, pessoa, dados.pasta)
    json_da_vaga.unlink()
    with pytest.raises(EntradaInvalida, match="Falta"):
        candidatura.ler_candidatura(repo, pessoa, dados.pasta)
    with pytest.raises(EntradaInvalida, match="Diga qual"):
        candidatura.confirmar(repo, pessoa, "  ", sim=True, detalhes="", hoje=date(2026, 12, 15))


def test_confirmar_nao_sem_candidatura_nao_mexe_em_nada(
    ambiente: tuple[RepositorioPessoasArquivos, Pessoa, ArmazemEmMemoria],
) -> None:
    repo, pessoa, _ = ambiente
    assert candidatura.confirmar(repo, pessoa, "SAP", sim=False, detalhes="", hoje=HOJE, vaga="xyz") == 0
    dados = preparar(ambiente)
    assert candidatura.confirmar(repo, pessoa, "SAP", sim=False, detalhes="", hoje=HOJE, vaga=CODIGO) == 0
    assert candidatura.confirmar(repo, pessoa, "SAP", sim=True, detalhes="", hoje=HOJE, vaga=CODIGO) == 0
    assert not (pessoa.pasta / "candidaturas" / dados.pasta / "curriculo.md").exists()


def test_conferir_corrige_acentos(
    ambiente: tuple[RepositorioPessoasArquivos, Pessoa, ArmazemEmMemoria],
) -> None:
    repo, pessoa, _ = ambiente
    dados = preparar(ambiente)
    pasta = pessoa.pasta / "candidaturas" / dados.pasta
    (pasta / "curriculo.md").write_text(
        CURRICULO + "\n## Resumo\n\nexperiencia com clientes\n", encoding="utf-8"
    )
    (pasta / "mensagem.md").write_text(MENSAGEM, encoding="utf-8")

    _, c = candidatura.conferir(repo, pessoa, CODIGO, CorretorDeAcento(), HOJE)
    assert "experiência com clientes" in (pasta / "curriculo.md").read_text(encoding="utf-8")
    assert c.corrigidos == ("experiencia -> experiência",) and not c.portugues
    assert "o script corrigiu acentos" in (pasta / "conferencia.md").read_text(encoding="utf-8")


def test_corpo_do_redator_com_partes_fixas(
    ambiente: tuple[RepositorioPessoasArquivos, Pessoa, ArmazemEmMemoria],
) -> None:
    repo, pessoa, _ = ambiente
    dados = preparar(ambiente)
    pasta = pessoa.pasta / "candidaturas" / dados.pasta
    (pessoa.pasta / "curriculo-base.md").write_text(
        BASE + "\n## Formação\n\n- **Administração** - Faculdade X - cursando\n", encoding="utf-8"
    )
    contato = {"email": "ana@exemplo.com", "telefone": "(11) 90000-0000"}
    gravar_yaml(pessoa.pasta / "perfil.yml", {**PERFIL, "nome": "Ana Lima", "contato": contato})
    (pasta / "corpo.md").write_text(
        "## Ferramentas\n\n- Excel intermediário e Word, SAP\n\n## Resumo\n\nexperiencia com Excel\n",
        encoding="utf-8",
    )
    (pasta / "mensagem.md").write_text(MENSAGEM, encoding="utf-8")

    _, c = candidatura.conferir(repo, pessoa, CODIGO, CorretorDeAcento(), HOJE)
    curriculo = (pasta / "curriculo.md").read_text(encoding="utf-8")
    # o script montou o curriculo.md: nome do perfil, Formação do currículo base, ordem fixa
    assert curriculo.startswith("# Ana Lima\n") and "Faculdade X" in curriculo
    assert curriculo.index("## Resumo") < curriculo.index("## Formação") < curriculo.index("## Ferramentas")
    assert "ana@exemplo.com | (11) 90000-0000" in curriculo
    # o acento foi corrigido no corpo.md (o arquivo do redator), não só no montado
    assert "experiência com Excel" in (pasta / "corpo.md").read_text(encoding="utf-8")
    assert "experiência com Excel" in curriculo and c.corrigidos == ("experiencia -> experiência",)

    tirados = candidatura.confirmar(repo, pessoa, "SAP", sim=False, detalhes="", hoje=HOJE, vaga=CODIGO)
    assert tirados == 1 and "SAP" not in (pasta / "corpo.md").read_text(encoding="utf-8")
    # o corpo.md mudou depois da conferência: o docx monta de novo e avisa
    avisos = candidatura.gerar_docx(repo, pessoa, CODIGO, EscritorFalso())[1]
    assert avisos and "mudaram depois da conferência" in avisos[0]
    assert "SAP" not in (pasta / "curriculo.md").read_text(encoding="utf-8")


def test_curriculo_geral(ambiente: tuple[RepositorioPessoasArquivos, Pessoa, ArmazemEmMemoria]) -> None:
    repo, pessoa, _ = ambiente
    preparar(ambiente)
    dados = candidatura.preparar_geral(repo, pessoa, ["Bibliotecário", "Auxiliar administrativo"], HOJE)
    pasta = pessoa.pasta / "candidaturas" / "geral"
    assert (
        dados.pasta == "geral"
        and dados.vaga.titulo == "Currículo geral: Bibliotecário, Auxiliar administrativo"
    )
    assert "- Bibliotecário" in (pasta / "vaga.md").read_text(encoding="utf-8")
    (pasta / "curriculo.md").write_text(CURRICULO, encoding="utf-8")
    (pasta / "mensagem.md").write_text(
        "Assunto: Apresentação profissional\n\nOlá!\n\nAna Lima", encoding="utf-8"
    )
    _, c = candidatura.conferir(repo, pessoa, "geral", CorretorFalso(), HOJE)
    assert c.situacao == "aprovado"  # sem empresa nem cargo para cobrar na mensagem
    assert "nome da empresa" not in (pasta / "conferencia.md").read_text(encoding="utf-8")
    assert candidatura.gerar_docx(repo, pessoa, "geral", EscritorFalso())[1] == []
    # não é candidatura: fica fora do acompanhamento (e, portanto, do guia e dos pendentes)
    assert [c.codigo for c in acompanhamento.ler_todas(repo, pessoa)] == [CODIGO]
