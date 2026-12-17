import json
from dataclasses import replace
from datetime import date, datetime

import pytest

from jobfinder.dominio.erros import BloqueioDoSite, EntradaInvalida, ErroDeRede
from jobfinder.dominio.vaga import DetalheVaga, PaginaDeVaga, Vaga
from jobfinder.infra.fontes.pagina_vaga import interpretar
from jobfinder.servicos import filtro
from tests.conftest import ArmazemEmMemoria

HOJE = date(2026, 12, 15)
AGORA = datetime(2026, 12, 15, 10, 0, 0)
PERFIL = {
    "preferencias": {
        "regimes_aceitos": ["CLT"],
        "modalidades_aceitas": ["presencial"],
        "cidades_aceitas": ["Recife"],
    },
    "palavras_eliminatorias": ["comissão"],
}


def pagina_ld(objeto: object, *, escapar: bool = False) -> str:
    bloco = json.dumps(objeto)
    if escapar:
        bloco = bloco.replace('"', "&quot;")
    return f'<html><head><script type="application/ld+json">{bloco}</script></head><body>x</body></html>'


VAGA_LD = {
    "@context": "https://schema.org/",
    "@type": "JobPosting",
    "title": "Auxiliar Administrativo",
    "description": "&lt;p&gt;Rotinas de escrit&oacute;rio.&lt;/p&gt;",
    "datePosted": "2026-12-01 10:00:00 -0300",
    "validThrough": "2027-01-31",
    "employmentType": ["INTERN"],
    "hiringOrganization": {"@type": "Organization", "name": "Empresa X"},
    "jobLocation": [
        {"@type": "Place", "address": {"addressLocality": "Recife", "addressRegion": "Pernambuco"}}
    ],
    "baseSalary": {
        "@type": "MonetaryAmount",
        "value": {"minValue": 1500, "maxValue": 1900, "unitText": "MONTH"},
    },
}


class TestPaginaDeVaga:
    def test_dados_estruturados(self) -> None:
        dados = interpretar(pagina_ld(VAGA_LD))
        assert dados == PaginaDeVaga(
            estruturado=True,
            titulo="Auxiliar Administrativo",
            empresa="Empresa X",
            cidade="Recife",
            estado="PE",
            contrato="estagio",
            publicada_em="2026-12-01",
            prazo="2027-01-31",
            salario="R$ 1.900,00",
            descricao="Rotinas de escritório.",
        )

    def test_grafo_remoto_e_contrato_em_texto(self) -> None:
        objeto = {
            **VAGA_LD,
            "jobLocationType": "TELECOMMUTE",
            "employmentType": "CLT",
            "baseSalary": {"value": {"value": 30, "unitText": "HOUR"}},
            "@type": ["JobPosting"],
        }
        dados = interpretar(pagina_ld({"@graph": [{"@type": "WebPage"}, objeto]}, escapar=True))
        assert (dados.modalidade, dados.contrato, dados.salario) == ("remoto", "CLT", "")

    def test_contrato_sem_traducao_certa_fica_vazio(self) -> None:
        objeto = {**VAGA_LD, "employmentType": "FULL_TIME", "baseSalary": {"value": "a combinar"}}
        dados = interpretar(pagina_ld(objeto))
        assert (dados.contrato, dados.salario) == ("", "")

    def test_sem_dados_estruturados_guarda_o_texto(self) -> None:
        pagina = (
            '<html><head><title>Vaga X</title><meta property="og:title" content="Atendente - Loja Y">'
            '<script type="application/ld+json">{quebrado</script><style>p{}</style></head>'
            "<body><script>var a=1;</script><h1>Atendente</h1><p>Atender clientes.</p></body></html>"
        )
        dados = interpretar(pagina)
        assert not dados.estruturado
        assert dados.titulo == "Atendente - Loja Y"
        assert dados.descricao == "Atendente Atender clientes."
        assert dados.como_detalhe("2026-12-15") == DetalheVaga(lido_em="2026-12-15", sem_conteudo=True)

    def test_sem_dados_estruturados_separa_cargo_e_empresa_do_titulo(self) -> None:
        pagina = (
            "<html><head><title>Atendimento Publicitário na empresa AGENCIA X - MARKETING | 99jobs.com"
            "</title></head><body><p>Todos trabalham em Home Office.</p></body></html>"
        )
        dados = interpretar(pagina)
        assert (dados.titulo, dados.empresa) == ("Atendimento Publicitário", "AGENCIA X - MARKETING")
        assert interpretar("<title>Atendente - Loja Y</title>").titulo == "Atendente - Loja Y"

    def test_titulo_pela_tag_title(self) -> None:
        assert interpretar("<title>Vaga &amp; Cia</title>").titulo == "Vaga & Cia"


def vaga_99(numero: int, **mudancas: object) -> Vaga:
    base = Vaga(
        id=f"99jobs:{numero}",
        fonte="99jobs",
        titulo=f"Atendente {numero}",
        empresa=f"Empresa {numero}",
        link=f"https://99jobs.com/empresa/jobs/{numero}-atendente",
        pagina_busca="p",
        cidade="Recife",
        estado="PE",
        modalidade="presencial",
        coletada_em="2026-12-15T09:00:00",
    )
    return replace(base, **mudancas)  # type: ignore[arg-type]


class LeitorFalso:
    def __init__(self, respostas: dict[str, PaginaDeVaga | Exception]) -> None:
        self.respostas = respostas
        self.abertas: list[str] = []

    def __call__(self, url: str) -> PaginaDeVaga:
        self.abertas.append(url)
        resposta = self.respostas.get(url, PaginaDeVaga(estruturado=False))
        if isinstance(resposta, Exception):
            raise resposta
        return resposta


class TestCompletar99jobs:
    def test_abre_so_o_que_precisa(self) -> None:
        armazem = ArmazemEmMemoria(
            brutos={
                "99jobs": [
                    vaga_99(1),
                    vaga_99(2, cidade="São Paulo"),  # descartada pela cidade: não abre
                    vaga_99(3, link="https://empresa.99jobs.com/vagas/3"),  # subdomínio sem dados
                    vaga_99(4, descricao="já tem"),
                    vaga_99(5),  # já lida antes
                    vaga_99(6),
                ]
            },
            detalhes={"99jobs:5": DetalheVaga(lido_em="2026-12-14", sem_conteudo=True)},
        )
        leitor = LeitorFalso({vaga_99(1).link: PaginaDeVaga(estruturado=True, descricao="Texto")})
        r = filtro.completar_99jobs(armazem, leitor, PERFIL, HOJE)
        assert leitor.abertas == [vaga_99(1).link, vaga_99(6).link]
        assert (r.lidas, r.sem_dados, r.faltaram, r.problema) == (1, 1, 0, None)
        assert armazem.detalhes["99jobs:1"].descricao == "Texto"
        assert armazem.detalhes["99jobs:6"].sem_conteudo

    def test_limite_e_parada_em_bloqueio(self) -> None:
        armazem = ArmazemEmMemoria(brutos={"99jobs": [vaga_99(n) for n in range(1, 6)]})
        leitor = LeitorFalso(
            {vaga_99(2).link: ErroDeRede("caiu"), vaga_99(3).link: BloqueioDoSite("captcha")}
        )
        r = filtro.completar_99jobs(armazem, leitor, PERFIL, HOJE, limite=4)
        assert len(leitor.abertas) == 3
        assert r.problema == "parei: captcha"
        assert (r.lidas, r.sem_dados, r.faltaram) == (0, 1, 4)
        assert set(armazem.detalhes) == {"99jobs:1"}


class TestFiltrar:
    def test_grava_tudo_e_conta(self) -> None:
        boa = vaga_99(1, descricao="Atender clientes", contrato="CLT")
        armazem = ArmazemEmMemoria(
            brutos={
                "99jobs": [
                    boa,
                    vaga_99(2),  # sem descrição -> verificar
                    vaga_99(3, contrato="PJ"),
                    vaga_99(4, descricao="Salário + comissão"),
                    replace(boa, id="99jobs:9", link="https://99jobs.com/e/jobs/9"),  # repetida
                ]
            },
            detalhes={"99jobs:2": DetalheVaga(lido_em="x", sem_conteudo=True)},
        )
        r = filtro.filtrar(armazem, PERFIL, HOJE, lambda: AGORA)
        assert (r.contar("candidata"), r.contar("verificar"), r.contar("descartada"), r.repetidas) == (
            1,
            1,
            2,
            1,
        )
        assert r.motivos == {"tipo de contrato": 1, "palavra eliminatória": 1}
        assert r.novas_na_lista == 2
        assert [c["id"] for c in armazem.candidatas] == ["99jobs:1", "99jobs:2"]
        assert armazem.candidatas[1]["situacao"] == "verificar"
        assert len(armazem.descartadas) == 3
        assert {linha.status for linha in armazem.lista} == {"novo", "verificar"}

    def test_detalhe_lido_entra_na_avaliacao(self) -> None:
        armazem = ArmazemEmMemoria(
            brutos={"99jobs": [vaga_99(1)]},
            detalhes={"99jobs:1": DetalheVaga(lido_em="x", descricao="Ganhe por comissão")},
        )
        r = filtro.filtrar(armazem, PERFIL, HOJE, lambda: AGORA)
        assert r.contar("descartada") == 1

    @pytest.mark.parametrize(
        ("motivo", "grupo"),
        [
            ("inscrições encerradas em 2026-12-01", "encerrada ou publicada há mais de 30 dias"),
            ("publicada há mais de 30 dias (2026-10-01)", "encerrada ou publicada há mais de 30 dias"),
            ("cargo que a pessoa não quer: 'x'", "cargo que a pessoa não quer"),
            ("sinal de golpe: 'kit inicial'", "sinal de golpe"),
            ("salário informado (R$ 1,00) abaixo", "salário abaixo do mínimo"),
            ("modalidade hibrido fora das aceitas", "modalidade (remoto, híbrido, presencial)"),
            ("vaga presencial em X-SP, fora das cidades aceitas", "cidade fora das aceitas"),
        ],
    )
    def test_categoria(self, motivo: str, grupo: str) -> None:
        assert filtro.categoria(motivo) == grupo


class TestLinkColado:
    def test_guarda_a_vaga(self) -> None:
        armazem = ArmazemEmMemoria()
        url = "https://empresa.gupy.io/jobs/77"
        leitor = LeitorFalso({url: PaginaDeVaga(estruturado=True, titulo="Recepcionista", empresa="Clínica")})
        vaga, organizada = filtro.colar_link(armazem, leitor, f" {url}#x ", lambda: AGORA)
        assert organizada
        assert (vaga.id, vaga.fonte, vaga.titulo, vaga.termos) == (
            f"link:{url}",
            "link",
            "Recepcionista",
            ["link colado"],
        )
        assert armazem.brutos["link"] == [vaga]
        # colar de novo não duplica; sem título, usa o endereço
        vaga2, organizada2 = filtro.colar_link(armazem, LeitorFalso({}), url, lambda: AGORA)
        assert not organizada2 and vaga2.titulo == url
        assert len(armazem.brutos["link"]) == 1

    def test_link_invalido_nao_abre_nada(self) -> None:
        leitor = LeitorFalso({})
        with pytest.raises(EntradaInvalida):
            filtro.colar_link(ArmazemEmMemoria(), leitor, "http://192.168.0.1/vaga", lambda: AGORA)
        assert leitor.abertas == []


def test_vaga_republicada_fica_para_verificar() -> None:
    def gupy(numero: int, data: str) -> Vaga:
        return Vaga(
            f"gupy:{numero}", "gupy", "Atendente", "Loja", f"https://loja.gupy.io/jobs/{numero}", "p",
            cidade="Recife", estado="PE", modalidade="presencial", contrato="CLT", publicada_em=data,
            descricao="Atendimento.",
        )  # fmt: skip

    armazem = ArmazemEmMemoria(brutos={"gupy": [gupy(1, "2026-12-10"), gupy(2, "2026-11-20")]})
    r = filtro.filtrar(armazem, PERFIL, HOJE, lambda: AGORA)
    [av] = r.avaliacoes
    assert av.situacao == "verificar"
    assert av.alertas == (
        "vaga republicada: a mesma vaga já tinha sido anunciada em 2026-11-20; "
        "pode ser vaga que nunca fecha, confira",
    )


def test_pagina_com_quebra_de_linha_dentro_do_texto() -> None:
    """99jobs (2026-12-17): o texto da descrição tem quebras de linha cruas, que o JSON estrito recusa."""
    pagina = (
        '<script type="application/ld+json">{"@type": "JobPosting", "title": "Estágio",\n'
        '"description": "&lt;p&gt;Atender chamados.\nRegistrar testes.&lt;/p&gt;"}</script>'
    )
    lida = interpretar(pagina)
    assert lida.estruturado and lida.titulo == "Estágio"
    assert "Atender chamados." in lida.descricao and "Registrar testes." in lida.descricao
