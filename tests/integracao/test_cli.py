"""A linha de comando de ponta a ponta, numa pasta temporária e sem internet."""

import json
import shutil
from functools import partial
from pathlib import Path

import pytest

from jobfinder import cli
from jobfinder.dominio.filtros import Recorte
from jobfinder.dominio.nota import nome_do_arquivo
from jobfinder.infra.arquivos import gravar_yaml
from jobfinder.infra.fontes import n99jobs
from jobfinder.infra.navegador import NavegadorEducado
from tests.conftest import ITEM_GUPY, PAGINA_99JOBS, RespostaFalsa, SessaoFalsa, pagina_gupy
from tests.pdf_simples import pdf_com_texto


def rodar(raiz: Path, *args: str) -> int:
    return cli.main(list(args), raiz=raiz)


def test_fluxo_de_pessoas(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert rodar(tmp_path, "lista") == 0
    assert "Nenhuma pessoa cadastrada" in capsys.readouterr().out
    assert rodar(tmp_path, "ativa") == 1
    assert "ERRO: Nenhuma pessoa ativa" in capsys.readouterr().out

    assert rodar(tmp_path, "novo", "Ana", "Lima") == 0
    assert "Pessoa cadastrada e ativa: Ana Lima (id: ana-lima)" in capsys.readouterr().out
    assert rodar(tmp_path, "novo", "Ana Lima") == 0
    assert "id 'ana-lima-2'" in capsys.readouterr().out
    assert rodar(tmp_path, "usar", "ana-lima") == 0
    assert rodar(tmp_path, "lista") == 0
    saida = capsys.readouterr().out
    assert "→ ana-lima " in saida
    assert "→ = pessoa ativa" in saida
    assert rodar(tmp_path, "ativa") == 0
    assert "etapa: falta colocar o currículo em entrada/" in capsys.readouterr().out
    assert rodar(tmp_path, "usar", "zzz") == 1
    assert rodar(tmp_path, "curriculo") == 1


def test_validar_resumo_e_curriculo(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    rodar(tmp_path, "novo", "Ana Lima")
    pasta = tmp_path / "pessoas" / "ana-lima"
    assert rodar(tmp_path, "validar") == 1  # ainda sem perfil
    gravar_yaml(pasta / "perfil.yml", {"nome": "Ana Lima"})
    capsys.readouterr()
    assert rodar(tmp_path, "validar") == 1
    assert "ERRO:" in capsys.readouterr().out
    gravar_yaml(
        pasta / "perfil.yml",
        {
            "nome": "Ana Lima",
            "escolaridade": {"nivel": "medio"},
            "cargos_desejados": ["Atendente"],
            "preferencias": {"regimes_aceitos": ["CLT"], "modalidades_aceitas": ["presencial"]},
            "salario_minimo": 1800,
        },
    )
    assert rodar(tmp_path, "validar") == 0
    assert "AVISO:" in capsys.readouterr().out
    assert rodar(tmp_path, "resumo") == 0
    assert "Salário mínimo: R$ 1.800,00" in capsys.readouterr().out
    (pasta / "entrada" / "cv.txt").write_text("cv", encoding="utf-8")
    assert rodar(tmp_path, "curriculo") == 0
    assert "pessoas/ana-lima/entrada/cv.txt" in capsys.readouterr().out


@pytest.fixture
def internet_falsa(monkeypatch: pytest.MonkeyPatch) -> SessaoFalsa:
    gupy_url, url_99 = (
        "https://portal.gupy.io/api/job-search/jobs?jobName=",
        "https://www.99jobs.com/opportunities/",
    )
    url_99 += "filtered_search?search%5Bterm%5D="
    remoto = "&workplaceType=remote"
    cheia, vazia = pagina_gupy([ITEM_GUPY]), pagina_gupy([])
    so_clt = n99jobs.endereco("atendente", Recorte(regimes=frozenset({"CLT"})))
    pagina1, pagina2 = "&limit=100&offset=0", "&limit=100&offset=100"
    sessao = SessaoFalsa(
        {
            gupy_url + "atendente" + pagina1: RespostaFalsa(200, cheia),
            gupy_url + "atendente" + pagina2: RespostaFalsa(200, vazia),
            gupy_url + "atendente" + remoto + pagina1: RespostaFalsa(200, cheia),
            gupy_url + "atendente" + remoto + pagina2: RespostaFalsa(200, vazia),
            url_99 + "atendente": RespostaFalsa(200, PAGINA_99JOBS),
            url_99 + "atendente&page=2": RespostaFalsa(200, '<div class="opportunities-list"></div>'),
            # perfil só com contrato CLT: a 99jobs recebe o filtro de nível (sem estágio, autônomo...)
            so_clt: RespostaFalsa(200, PAGINA_99JOBS),
            so_clt + "&page=2": RespostaFalsa(200, '<div class="opportunities-list"></div>'),
        }
    )
    sessao.close = lambda: None  # type: ignore[attr-defined]
    monkeypatch.setattr(cli, "criar_sessao", lambda: sessao)
    monkeypatch.setattr(cli, "NavegadorEducado", partial(NavegadorEducado, pausa=0))
    return sessao


def test_buscar_de_teste(
    tmp_path: Path, internet_falsa: SessaoFalsa, capsys: pytest.CaptureFixture[str]
) -> None:
    saida = tmp_path / "teste"
    assert rodar(tmp_path, "buscar", "--teste", "atendente", "--saida", str(saida)) == 0
    texto = capsys.readouterr().out
    assert "gupy: 1 vagas (1 de 1 termos)" in texto
    assert "99jobs: 1 vagas (1 de 1 termos)" in texto
    assert "2 vagas no total, 2 novas" in texto
    assert (saida / "vagas" / "vagas.csv").exists()
    assert rodar(tmp_path, "buscar", "--teste", "atendente", "--saida", str(saida)) == 0
    assert "gupy: 1 vagas" in capsys.readouterr().out  # sem limite de uma busca por dia


def test_buscar_da_pessoa(
    tmp_path: Path, internet_falsa: SessaoFalsa, capsys: pytest.CaptureFixture[str]
) -> None:
    rodar(tmp_path, "novo", "Ana Lima")
    pasta = tmp_path / "pessoas" / "ana-lima"
    assert rodar(tmp_path, "buscar") == 1  # sem perfil
    gravar_yaml(pasta / "perfil.yml", {"nome": "Ana Lima", "cargos_desejados": []})
    assert rodar(tmp_path, "buscar") == 1  # sem cargos
    gravar_yaml(pasta / "perfil.yml", {"nome": "Ana Lima", "cargos_desejados": ["atendente"]})
    capsys.readouterr()
    assert rodar(tmp_path, "buscar", "gupy") == 0
    assert "Termos buscados (1): atendente" in capsys.readouterr().out
    assert (pasta / "vagas" / "vagas.csv").exists()
    assert not (pasta / "vagas" / "bruto" / "99jobs.json").exists()


def test_buscar_so_remoto_usa_filtro_do_site(
    tmp_path: Path, internet_falsa: SessaoFalsa, capsys: pytest.CaptureFixture[str]
) -> None:
    rodar(tmp_path, "novo", "Ana Lima")
    perfil = {
        "nome": "Ana Lima",
        "cargos_desejados": ["atendente"],
        "preferencias": {"modalidades_aceitas": ["remoto"]},
    }
    gravar_yaml(tmp_path / "pessoas" / "ana-lima" / "perfil.yml", perfil)
    capsys.readouterr()
    assert rodar(tmp_path, "buscar", "gupy") == 0
    texto = capsys.readouterr().out
    assert "Filtro do próprio site: só vagas remoto (de casa)." in texto
    assert "gupy: 1 vagas (1 de 1 termos)" in texto
    pedidos = [u for u in internet_falsa.pedidos if "job-search" in u]
    assert len(pedidos) == 2  # páginas 1 e 2 (a 2 vem vazia: para)
    assert all("workplaceType=remote" in u for u in pedidos)


@pytest.mark.parametrize(
    "args",
    [
        ["buscar", "linkedin"],
        ["buscar", "--teste", "x"],
    ],
)
def test_buscar_entradas_invalidas(tmp_path: Path, args: list[str]) -> None:
    assert rodar(tmp_path, *args) == 1


def test_buscar_teste_nao_pode_gravar_em_pessoas(tmp_path: Path) -> None:
    assert rodar(tmp_path, "buscar", "--teste", "x", "--saida", str(tmp_path / "pessoas" / "a")) == 1


def test_erro_inesperado_nao_mostra_stack_trace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def quebra(*_: object) -> None:
        raise RuntimeError("detalhe interno")

    monkeypatch.setattr("jobfinder.servicos.pessoas.listar", quebra)
    assert rodar(tmp_path, "lista") == 2
    saida = capsys.readouterr().out
    assert "Erro inesperado" in saida
    assert "detalhe interno" not in saida
    assert "Traceback" not in saida
    assert rodar(tmp_path, "--debug", "lista") == 2
    assert "detalhe interno" in capsys.readouterr().out


def test_formulario_e_preferencias(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    rodar(tmp_path, "novo", "Ana Lima")
    pasta = tmp_path / "pessoas" / "ana-lima"
    (pasta / "entrada" / "cv.pdf").write_bytes(
        pdf_com_texto(["Ana Lima", "Osasco - SP | ana@exemplo.com"] + ["Atendimento ao público"] * 12)
    )
    assert rodar(tmp_path, "curriculo") == 0
    assert "entrada/curriculo.txt" in capsys.readouterr().out
    assert rodar(tmp_path, "formulario") == 0
    assert "Formulário gravado: pessoas/ana-lima/entrada/formulario.md" in capsys.readouterr().out
    assert rodar(tmp_path, "formulario") == 1
    assert rodar(tmp_path, "formulario", "--refazer") == 0

    assert rodar(tmp_path, "preferencias") == 1
    assert "Não encontrei modelos/perfil-modelo.yml" in capsys.readouterr().out
    (tmp_path / "modelos").mkdir()
    shutil.copy(Path(__file__).parents[2] / "modelos" / "perfil-modelo.yml", tmp_path / "modelos")
    assert rodar(tmp_path, "preferencias") == 1
    assert "falta responder" in capsys.readouterr().out

    formulario = pasta / "entrada" / "formulario.md"
    texto = formulario.read_text(encoding="utf-8")
    for antigo, novo in [
        ("(*):\n", "(*): atendente\n"),
        ("- [ ] CLT", "- [X] CLT"),
        ("- [ ] Remoto", "- [X] Remoto"),
        ("- [ ] Júnior", "- [X] Júnior"),
        ("- [ ] Ensino médio completo", "- [X] Ensino médio completo"),
        ("Pode usar várias linhas.\n", "Pode usar várias linhas.\n\nSei usar o Canva desde 2023.\n"),
    ]:
        texto = texto.replace(antigo, novo, 1)
    formulario.write_text(texto, encoding="utf-8")
    assert rodar(tmp_path, "preferencias") == 0
    saida = capsys.readouterr().out
    assert "Perfil gravado: pessoas/ana-lima/perfil.yml" in saida
    assert "resposta da pergunta 8 guardada" in saida
    assert "AVISO: Aceita remoto, mas não informou o computador." in saida
    (pasta / "entrada" / "habilidades.yml").write_text("palavras_chave: [Canva]\n", encoding="utf-8")
    assert rodar(tmp_path, "preferencias") == 0
    assert "habilidades do perfilador incluídas" in capsys.readouterr().out
    assert rodar(tmp_path, "validar") == 0


PERFIL_ANA = {
    "nome": "Ana Lima",
    "cargos_desejados": ["atendente"],
    "preferencias": {
        "regimes_aceitos": ["CLT"],
        "modalidades_aceitas": ["remoto", "hibrido", "presencial"],
        "cidades_aceitas": ["Recife", "Campinas"],
    },
    "palavras_eliminatorias": ["comissão"],
}
PAGINA_DA_VAGA_99 = (
    '<script type="application/ld+json">{"@type": "JobPosting", "title": "Assistente", '
    '"description": "Atendimento por telefone. Salário fixo + comissão.", "datePosted": "2026-12-10"}'
    "</script>"
)


def test_buscar_completa_99jobs_e_filtra(
    tmp_path: Path, internet_falsa: SessaoFalsa, capsys: pytest.CaptureFixture[str]
) -> None:
    rodar(tmp_path, "novo", "Ana Lima")
    pasta = tmp_path / "pessoas" / "ana-lima"
    gravar_yaml(pasta / "perfil.yml", PERFIL_ANA)
    link_99 = "https://99jobs.com/empresa-x/jobs/555-assistente-de-atendimento-ao-cliente"
    internet_falsa.respostas[link_99] = RespostaFalsa(200, PAGINA_DA_VAGA_99, link_99)
    capsys.readouterr()
    assert rodar(tmp_path, "buscar") == 0
    saida = capsys.readouterr().out
    assert "99jobs: abri 1 páginas de vaga (1 com a descrição, 0 sem os dados)" in saida
    assert "1 vagas boas para avaliar" in saida
    assert "1 vagas descartadas e 0 repetidas" in saida
    assert "- palavra eliminatória: 1" in saida
    assert link_99 in internet_falsa.pedidos
    candidatas = json.loads((pasta / "vagas" / "candidatas.json").read_text(encoding="utf-8"))
    assert [v["id"] for v in candidatas["vagas"]] == ["gupy:101"]
    descartadas = (pasta / "vagas" / "descartadas.csv").read_text(encoding="utf-8-sig")
    assert "tem a palavra eliminatória 'comissao'" in descartadas

    # rodar de novo não abre a página da vaga outra vez, e o filtrar sozinho dá o mesmo resultado
    internet_falsa.pedidos.clear()
    assert rodar(tmp_path, "buscar") == 0
    assert link_99 not in internet_falsa.pedidos
    capsys.readouterr()
    assert rodar(tmp_path, "filtrar") == 0
    assert "1 vagas boas para avaliar" in capsys.readouterr().out


def test_filtrar_sem_perfil(tmp_path: Path) -> None:
    rodar(tmp_path, "novo", "Ana Lima")
    assert rodar(tmp_path, "filtrar") == 1


def test_link_colado(tmp_path: Path, internet_falsa: SessaoFalsa, capsys: pytest.CaptureFixture[str]) -> None:
    rodar(tmp_path, "novo", "Ana Lima")
    gravar_yaml(tmp_path / "pessoas" / "ana-lima" / "perfil.yml", PERFIL_ANA)
    boa = "https://www.vagas.exemplo.com.br/vaga/1"
    ruim = "https://www.vagas.exemplo.com.br/vaga/2"
    internet_falsa.respostas[boa] = RespostaFalsa(
        200,
        '<script type="application/ld+json">{"@type": "JobPosting", "title": "Recepcionista", '
        '"hiringOrganization": {"name": "Clínica Boa"}, "jobLocationType": "TELECOMMUTE", '
        '"description": "Atender pacientes.", "datePosted": "2026-12-14"}</script>',
        boa,
    )
    internet_falsa.respostas[ruim] = RespostaFalsa(
        200, "<title>Vendedor</title><p>Ganhos por comissão</p>", ruim
    )
    capsys.readouterr()
    assert rodar(tmp_path, "link", boa) == 0
    saida = capsys.readouterr().out
    assert "Vaga lida: Recepcionista (Clínica Boa)" in saida
    assert "passou nos filtros" in saida
    assert rodar(tmp_path, "link", ruim) == 0
    saida = capsys.readouterr().out
    assert "não tinha os dados organizados" in saida
    assert "Resultado: descartada" in saida
    assert rodar(tmp_path, "link", "http://localhost/vaga") == 1
    internet_falsa.respostas["https://www.vagas.exemplo.com.br/robots.txt"] = RespostaFalsa(
        200, "User-agent: *\nDisallow: /", "https://www.vagas.exemplo.com.br/robots.txt"
    )
    assert rodar(tmp_path, "link", "https://www.vagas.exemplo.com.br/vaga/3") == 1
    assert "robots.txt não permite" in capsys.readouterr().out


def test_triar_nota_e_responder(
    tmp_path: Path, internet_falsa: SessaoFalsa, capsys: pytest.CaptureFixture[str]
) -> None:
    rodar(tmp_path, "novo", "Ana Lima")
    pasta = tmp_path / "pessoas" / "ana-lima"
    gravar_yaml(pasta / "perfil.yml", {**PERFIL_ANA, "palavras_chave": ["Excel"]})
    assert rodar(tmp_path, "buscar", "gupy") == 0
    capsys.readouterr()

    assert rodar(tmp_path, "triar") == 0
    saida = capsys.readouterr().out
    nome = nome_do_arquivo("gupy:101")
    assert f"lote 1: {nome}" in saida
    entrada = (pasta / "vagas" / "avaliacao" / "entrada" / f"{nome}.md").read_text(encoding="utf-8")
    assert "gupy:101" in entrada and "Atender clientes" in entrada

    avaliacao = {
        "vaga": "gupy:101",
        "requisitos": [
            {"nome": "Excel", "obrigatorio": True, "situacao": "tem", "origem": "perfil"},
            {"nome": "Arquivo de documentos", "obrigatorio": True, "situacao": "incerto"},
        ],
        "cargo": 26,
        "clareza": 8,
        "empresa_identificada": True,
        "exige": {},
        "golpe": "",
    }
    (pasta / "vagas" / "avaliacao" / f"{nome}.json").write_text(json.dumps(avaliacao), encoding="utf-8")
    assert rodar(tmp_path, "nota") == 0
    saida = capsys.readouterr().out
    assert "1 vagas esperando resposta da pessoa" in saida
    perguntas = (pasta / "vagas" / "perguntas.md").read_text(encoding="utf-8")
    assert "## Arquivo de documentos (1 vaga)" in perguntas

    assert rodar(tmp_path, "responder", "Arquivo de documentos", "talvez") == 1
    assert rodar(tmp_path, "responder", "Arquivo de documentos", "sim", "estágio", "na", "escola") == 0
    respostas = (pasta / "entrada" / "respostas.md").read_text(encoding="utf-8")
    assert "perguntas sobre as vagas" in respostas
    assert "- Arquivo de documentos: sim. estágio na escola" in respostas
    assert "Arquivo de documentos" in (pasta / "entrada" / "requisitos.yml").read_text(encoding="utf-8")
    capsys.readouterr()

    assert rodar(tmp_path, "nota") == 0
    saida = capsys.readouterr().out
    assert "esperando resposta" not in saida
    linhas = (pasta / "vagas" / "vagas.csv").read_text(encoding="utf-8-sig")
    assert ";verificar;" in linhas or ";novo;" in linhas
    assert rodar(tmp_path, "triar") == 0
    assert "Nenhuma vaga esperando leitura" in capsys.readouterr().out


class _CorretorSemErros:
    def __enter__(self) -> "_CorretorSemErros":
        return self

    def __exit__(self, *_: object) -> None:
        return None

    def verificar(self, texto: str) -> list[object]:
        return []


def _vaga_lida(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> tuple[Path, str]:
    """Ana Lima com uma vaga da Gupy já lida pela IA (nota A). Devolve (pasta da pessoa, código da vaga)."""
    rodar(tmp_path, "novo", "Ana Lima")
    pasta = tmp_path / "pessoas" / "ana-lima"
    gravar_yaml(pasta / "perfil.yml", {**PERFIL_ANA, "palavras_chave": ["Excel"]})
    (pasta / "curriculo-base.md").write_text(
        "# Ana Lima\n\n- Excel e atendimento a clientes\n", encoding="utf-8"
    )
    assert rodar(tmp_path, "preparar") == 0
    assert "Nenhuma vaga com nota acima de 60" in capsys.readouterr().out
    assert rodar(tmp_path, "buscar", "gupy") == 0
    nome = nome_do_arquivo("gupy:101")
    avaliacao = {  # clareza e empresa_identificada antigos: aceitos e ignorados (agora são do script)
        "vaga": "gupy:101",
        "requisitos": [{"nome": "Excel", "obrigatorio": True, "situacao": "tem", "origem": "perfil"}],
        "cargo": 26,
        "clareza": 8,
        "empresa_identificada": True,
        "exige": {},
        "golpe": "",
    }
    (pasta / "vagas" / "avaliacao").mkdir()
    (pasta / "vagas" / "avaliacao" / f"{nome}.json").write_text(json.dumps(avaliacao), encoding="utf-8")
    capsys.readouterr()
    return pasta, nome


MENSAGEM_ANA = "Assunto: Candidatura para Auxiliar Administrativo\n\nOlá, Empresa Exemplo!\n\nAna Lima"


def test_candidatura_pela_linha_de_comando(
    tmp_path: Path,
    internet_falsa: SessaoFalsa,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(cli, "CorretorLanguageTool", _CorretorSemErros)
    pasta, nome = _vaga_lida(tmp_path, capsys)

    assert rodar(tmp_path, "preparar") == 0
    assert nome in capsys.readouterr().out
    assert rodar(tmp_path, "preparar", "--boas") == 0
    saida = capsys.readouterr().out
    assert f"candidaturas/empresa-exemplo-auxiliar-administrativo-{nome}/" in saida
    candidatura = pasta / "candidaturas" / f"empresa-exemplo-auxiliar-administrativo-{nome}"
    assert rodar(tmp_path, "preparar") == 0
    assert "[já preparada" in capsys.readouterr().out

    assert rodar(tmp_path, "conferir", nome) == 1
    assert "O redator (IA) ainda não escreveu" in capsys.readouterr().out
    (candidatura / "curriculo.md").write_text("# Ana Lima\n\n- Excel e SAP\n", encoding="utf-8")
    (candidatura / "mensagem.md").write_text(MENSAGEM_ANA, encoding="utf-8")
    assert rodar(tmp_path, "conferir", nome) == 1
    saida = capsys.readouterr().out
    assert "Situação: CONFIRMAR" in saida and 'CONFIRMAR com a pessoa: "SAP"' in saida
    assert rodar(tmp_path, "confirmar", "SAP", "talvez") == 1
    assert rodar(tmp_path, "confirmar", "SAP", "sim", "usei", "em", "2023", "--vaga", nome) == 0
    assert "confirmado pela pessoa" in capsys.readouterr().out
    assert rodar(tmp_path, "conferir", nome) == 0
    assert "Situação: APROVADO" in capsys.readouterr().out
    assert rodar(tmp_path, "docx", nome) == 0
    saida = capsys.readouterr().out
    assert "curriculo.docx" in saida and "Atenção" not in saida
    assert (candidatura / "curriculo.docx").exists()
    assert rodar(tmp_path, "confirmar", "Trello", "nao") == 0
    assert "NÃO confirmado" in capsys.readouterr().out


def test_confirmar_e_acompanhamento_pela_linha_de_comando(
    tmp_path: Path,
    internet_falsa: SessaoFalsa,
    capsys: pytest.CaptureFixture[str],
) -> None:
    pasta, nome = _vaga_lida(tmp_path, capsys)
    assert rodar(tmp_path, "preparar", nome) == 0
    candidatura = pasta / "candidaturas" / f"empresa-exemplo-auxiliar-administrativo-{nome}"

    # "não" com --vaga: o script tira o dado dos itens curtos de lista
    (candidatura / "curriculo.md").write_text("# Ana Lima\n\n- Excel, Trello\n", encoding="utf-8")
    assert rodar(tmp_path, "confirmar", "Trello", "nao", "--vaga", nome) == 0
    assert "tirou o dado de 1 item(ns)" in capsys.readouterr().out
    assert (candidatura / "curriculo.md").read_text(encoding="utf-8") == "# Ana Lima\n\n- Excel\n"

    # fase 5: envio, pendentes, follow-up e resposta da empresa
    assert rodar(tmp_path, "pendentes") == 0
    saida = capsys.readouterr().out
    assert "ainda não enviadas (1)" in saida and "Nenhuma candidatura sem resposta" in saida
    assert rodar(tmp_path, "enviada", nome, "2020-01-01") == 0
    assert "enviada em 2020-01-01" in capsys.readouterr().out
    assert rodar(tmp_path, "pendentes", "--dias", "3") == 0
    assert f"{nome}: Auxiliar Administrativo" in capsys.readouterr().out
    assert rodar(tmp_path, "followup", nome) == 0
    assert "followup.md" in capsys.readouterr().out and (candidatura / "followup.md").exists()
    assert rodar(tmp_path, "retorno", nome, "chamou", "para", "entrevista") == 0
    assert "respondeu: chamou para entrevista" in capsys.readouterr().out
    assert rodar(tmp_path, "pendentes") == 0
    assert "respondida em" in (pasta / "acompanhamento.md").read_text(encoding="utf-8")


def test_conferir_base_pela_linha_de_comando(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    rodar(tmp_path, "novo", "Ana Lima")
    pasta = tmp_path / "pessoas" / "ana-lima"
    gravar_yaml(pasta / "perfil.yml", PERFIL_ANA)
    (pasta / "entrada" / "curriculo.txt").write_text("Ana Lima\nExcel básico\n", encoding="utf-8")
    (pasta / "curriculo-base.md").write_text(
        "# Ana Lima\n\n## Ferramentas\n\n- Excel básico\n", encoding="utf-8"
    )
    capsys.readouterr()
    assert rodar(tmp_path, "conferir-base") == 0
    assert "Tudo o que o currículo base diz tem origem" in capsys.readouterr().out
    (pasta / "curriculo-base.md").write_text("# Ana Lima\n\n## Ferramentas\n\n- SAP\n", encoding="utf-8")
    assert rodar(tmp_path, "conferir-base") == 1
    assert 'SEM ORIGEM: "SAP"' in capsys.readouterr().out


def test_guia_e_perguntas(
    tmp_path: Path,
    internet_falsa: SessaoFalsa,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rodar(tmp_path, "novo", "Ana Lima")
    capsys.readouterr()
    assert rodar(tmp_path, "guia") == 0
    saida = capsys.readouterr().out
    assert saida.startswith("Pessoa: Ana Lima") and "Próximo passo [você]: coloque o currículo" in saida

    pasta = tmp_path / "pessoas" / "ana-lima"
    gravar_yaml(pasta / "perfil.yml", {**PERFIL_ANA, "palavras_chave": ["Excel"]})
    (pasta / "curriculo-base.md").write_text("# Ana Lima\n\n- Excel\n", encoding="utf-8")
    entrada = pasta / "entrada"
    (entrada / "curriculo.txt").write_text("Ana Lima\nExcel", encoding="utf-8")
    (entrada / "formulario.md").write_text("respondido", encoding="utf-8")
    (entrada / "analise.md").write_text("## Perguntas\n\n1. Onde você trabalhou em 2023?\n", encoding="utf-8")
    (entrada / "conferencia-base.md").write_text("- situação: **aprovado**\n", encoding="utf-8")
    assert rodar(tmp_path, "buscar", "gupy") == 0
    nome = nome_do_arquivo("gupy:101")
    avaliacao = {
        "vaga": "gupy:101",
        "requisitos": [
            {"nome": "Excel", "obrigatorio": True, "situacao": "tem", "origem": "perfil"},
            {"nome": "Arquivo de documentos", "obrigatorio": True, "situacao": "incerto"},
        ],
        "cargo": 26,
        "exige": {},
        "golpe": "",
    }
    (pasta / "vagas" / "avaliacao").mkdir()
    (pasta / "vagas" / "avaliacao" / f"{nome}.json").write_text(json.dumps(avaliacao), encoding="utf-8")
    lista = (pasta / "vagas" / "vagas.csv").read_text(encoding="utf-8-sig")
    capsys.readouterr()

    assert rodar(tmp_path, "guia") == 0
    saida = capsys.readouterr().out
    assert "Perguntas esperando a sua resposta: 2 (python jf.py perguntas)" in saida
    assert "Próximo passo [você]: responda as perguntas no terminal" in saida
    assert (pasta / "vagas" / "vagas.csv").read_text(encoding="utf-8-sig") == lista  # o guia não grava

    digitado = iter(["Na loja X, de março a dezembro", "sim", "estágio na escola"])
    monkeypatch.setattr("builtins.input", lambda _="": next(digitado))
    assert rodar(tmp_path, "perguntas") == 0
    saida = capsys.readouterr().out
    assert "2 resposta(s) gravada(s)" in saida and "O perfilador usa as respostas" in saida
    assert "Lista de vagas atualizada" in saida
    respostas = (entrada / "respostas.md").read_text(encoding="utf-8")
    assert "1. Na loja X, de março a dezembro" in respostas
    assert "- Arquivo de documentos: sim. estágio na escola" in respostas

    assert rodar(tmp_path, "perguntas") == 0
    assert "Nenhuma pergunta pendente" in capsys.readouterr().out
    assert rodar(tmp_path, "guia") == 0
    assert (
        "Próximo passo [você]: 1 vaga(s) boa(s) (nota acima de 60) sem candidatura" in capsys.readouterr().out
    )

    # a pessoa para no meio (Ctrl+C): o comando termina sem erro e avisa
    (entrada / "conferencia-base.md").write_text(
        '- situação: **confirmar**\n\n## Sem origem\n\n- "Power BI". Linha: x\n', encoding="utf-8"
    )

    def parar(_: str = "") -> str:
        raise KeyboardInterrupt

    monkeypatch.setattr("builtins.input", parar)
    assert rodar(tmp_path, "perguntas") == 0
    assert "Parou antes do fim" in capsys.readouterr().out


def test_versao(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        rodar(tmp_path, "--versao")
    saida = capsys.readouterr().out.strip()
    assert saida.startswith("JobFinder 20")  # a data da versão: AAAA.MM.DD


def test_triar_abre_antes_a_pagina_das_vagas_sem_texto(
    tmp_path: Path, internet_falsa: SessaoFalsa, capsys: pytest.CaptureFixture[str]
) -> None:
    """Regra de 2026-12-17: antes da IA ler (e de qualquer pergunta), o robô tenta abrir a página da vaga."""
    rodar(tmp_path, "novo", "Ana Lima")
    pasta = tmp_path / "pessoas" / "ana-lima"
    gravar_yaml(pasta / "perfil.yml", PERFIL_ANA)
    link_99 = "https://99jobs.com/empresa-x/jobs/555-assistente-de-atendimento-ao-cliente"
    internet_falsa.respostas[link_99] = RespostaFalsa(500, "", link_99)  # na busca, a página falhou
    assert rodar(tmp_path, "buscar") == 0
    internet_falsa.respostas[link_99] = RespostaFalsa(200, PAGINA_DA_VAGA_99, link_99)
    internet_falsa.pedidos.clear()
    assert rodar(tmp_path, "triar", "--sem-internet") == 0
    assert link_99 not in internet_falsa.pedidos
    capsys.readouterr()
    assert rodar(tmp_path, "triar") == 0
    assert link_99 in internet_falsa.pedidos
    assert "99jobs: abri 1 páginas de vaga (1 com a descrição, 0 sem os dados)" in capsys.readouterr().out


def test_geral(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    rodar(tmp_path, "novo", "Ana Lima")
    pasta = tmp_path / "pessoas" / "ana-lima"
    gravar_yaml(pasta / "perfil.yml", PERFIL_ANA)
    capsys.readouterr()
    assert rodar(tmp_path, "geral") == 0
    assert "Currículo geral preparado: pessoas/ana-lima/candidaturas/geral/" in capsys.readouterr().out
    assert (pasta / "candidaturas" / "geral" / "vaga.json").exists()
