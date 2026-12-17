"""Robôs do CIEE e da Cia de Talentos (2026-12-17), com respostas de exemplo (sem internet)."""

import json
from dataclasses import replace
from datetime import date

import pytest

from jobfinder.dominio.erros import BloqueioDoSite, ErroDeRede, PaginaMudou
from jobfinder.dominio.filtros import Recorte
from jobfinder.dominio.vaga import Vaga
from jobfinder.infra.fontes import cia_de_talentos, ciee
from tests.conftest import NavegadorFalso

ITEM_CIEE: dict[str, object] = {
    "codigoVaga": 6236540,
    "tipoVaga": "ESTAGIO",
    "nomeEmpresa": "EMPRESA EXEMPLO LTDA",
    "areaAtuacao": None,
    "areaProfissional": "Administrativa - TÉC.",
    "salario": None,
    "bolsaAuxilio": 1250.5,
    "tipoAuxilioBolsa": "Mensal",
    "beneficios": [{"codigo": 1, "beneficio": "Vale-transporte", "valor": 0}],
    "descricao": "Educação superior - graduação",
    "local": {"bairro": "Centro", "cidade": "Belém", "uf": "PA"},
    "tipoHorario": "DEFINIDO",
    "horarioEntrada": "09:00:00",
    "horarioSaida": "15:00:00",
    "atividades": ["Organizar documentos", "Atender o público", ""],
    "requisitos": {"semestreInicio": 3, "semestreFinal": 8, "escolas": None},
    "nivelEscolar": "SU",
}
CIDADES = json.dumps(
    {
        "content": [
            {"id": 2501906, "cityName": "BELÉM", "state": {"initials": "PB"}, "cityCode": 2501906},
            {"id": 1501402, "cityName": "BELÉM", "state": {"initials": "PA"}, "cityCode": 1501402},
        ]
    }
)
BELEM = Recorte(frozenset({"presencial"}), "Pará", ("belem",))


def vitrine(itens: list[dict[str, object]]) -> str:
    return json.dumps({"content": itens, "totalElements": len(itens)})


class TestCiee:
    def test_interpreta_vaga(self) -> None:
        [v] = ciee.interpretar(vitrine([ITEM_CIEE]), "https://busca")
        assert v.id == "ciee:6236540"
        assert (v.titulo, v.empresa, v.cidade, v.estado) == (
            "Estágio - Administrativa - TÉC.",
            "EMPRESA EXEMPLO LTDA",
            "Belém",
            "PA",
        )
        assert v.link == "https://portal.ciee.org.br/quero-uma-vaga/?codigoVaga=6236540"
        assert (v.contrato, v.modalidade, v.salario) == ("estagio", "", "R$ 1.250,50")
        assert v.descricao == (
            "Tipo de vaga: Estágio. Área profissional: Administrativa - TÉC."
            " Ramo da empresa: Educação superior - graduação. Nível de ensino: educação superior."
            " Semestre: a partir do 3º (até o 8º)."
            " Bolsa-auxílio: R$ 1.250,50 (mensal). Horário: 09:00 às 15:00. Benefícios: Vale-transporte."
            " Bairro: Centro. Atividades: Organizar documentos; Atender o público."
        )

    def test_vaga_com_pouco_dado(self) -> None:
        item = {"codigoVaga": 7, "tipoVaga": "APRENDIZ", "local": None, "bolsaAuxilio": 0}
        [v] = ciee.interpretar(vitrine([item, {"tipoVaga": "ESTAGIO"}]), "u")  # sem código: fica de fora
        assert (v.titulo, v.contrato, v.salario, v.cidade) == ("Jovem aprendiz", "aprendiz", "", "")
        assert v.descricao == "Tipo de vaga: Jovem aprendiz."

    @pytest.mark.parametrize("resposta", ["<html></html>", '{"pageable": {}}', '{"content": 3}'])
    def test_resposta_mudou(self, resposta: str) -> None:
        with pytest.raises(PaginaMudou):
            ciee.interpretar(resposta, "u")

    def test_codigo_da_cidade_pelo_estado(self) -> None:
        assert ciee.codigo_da_cidade(CIDADES, "belem", "PA") == 1501402
        assert ciee.codigo_da_cidade(CIDADES, "belem", "SP") is None
        with pytest.raises(PaginaMudou):
            ciee.codigo_da_cidade("[]", "belem", "PA")

    @pytest.mark.parametrize(
        ("regimes", "tipos"),
        [
            (frozenset(), ("",)),
            (frozenset({"estagio", "aprendiz", "CLT"}), ("",)),
            (frozenset({"estagio", "CLT"}), ["ESTAGIO"]),
            (frozenset({"CLT", "PJ"}), None),
        ],
    )
    def test_tipos_da_busca(self, regimes: frozenset[str], tipos: object) -> None:
        assert ciee.tipos_da_busca(regimes) == tipos

    def test_buscar_cidade_uma_vez_por_rodada(self) -> None:
        busca = ciee.endereco(1501402, "ESTAGIO")
        assert busca == (
            "https://api.ciee.org.br/vagas/vitrine-vaga/publicadas?page=0&size=100&sort=codigoVaga,desc"
            "&codigoMunicipio=1501402&tipoVaga=ESTAGIO"
        )
        nav = NavegadorFalso(
            {"https://api.ciee.org.br/core/city/search?filter=belem": CIDADES, busca: vitrine([ITEM_CIEE])}
        )
        fonte = ciee.FonteCiee()
        recorte = Recorte(BELEM.modalidades, BELEM.estado, BELEM.cidades, regimes=frozenset({"estagio"}))
        assert [v.id for v in fonte.buscar(nav, "auxiliar", recorte)] == ["ciee:6236540"]
        assert fonte.buscar(nav, "recepcionista", recorte) == []  # a vitrine ignora o cargo
        assert fonte.buscar(nav, "auxiliar", recorte, pagina=2) == []  # a 1ª página já era a última
        assert len(nav.pedidos) == 2  # busca de cidade só uma vez

    def test_sem_cidade_ou_sem_estagio_nao_busca(self) -> None:
        nav = NavegadorFalso()
        fonte = ciee.FonteCiee()
        assert fonte.buscar(nav, "x", Recorte(frozenset({"remoto"}))) == []
        assert (
            fonte.buscar(nav, "x", Recorte(estado="Pará", cidades=("belem",), regimes=frozenset({"CLT"})))
            == []
        )
        assert nav.pedidos == []

    def test_cidade_que_o_ciee_nao_conhece(self) -> None:
        nav = NavegadorFalso({"https://api.ciee.org.br/core/city/search?filter=belem": '{"content": []}'})
        assert ciee.FonteCiee().buscar(nav, "x", BELEM) == []
        assert len(nav.pedidos) == 1


ITEM_CT: dict[str, object] = {
    "opportunityId": 3220,  # o site manda número
    "opportunityName": "Estágio em Marketing | Botucatu- SP",
    "opportunityDescription": "<p>Voc&ecirc; gosta de <b>comunica&ccedil;&atilde;o</b>?</p>",
    "inscriptionEnd": "None",
    "opportunityLocations": "Botucatu- SP",
    "opportunityAreas": "Área: Diversas",
    "opportunityHotsiteUrl": "https://vagas.ciadetalentos.com.br/hotsite/estagio3220",
    "opportunityInscriptionUrl": "https://www.atsglobe.com/candidate-ui/#/login/candidacy-registration/3220",
    "companyName": "Empresa Exemplo",
    "hiringType": "Estágio Superior",
    "selectionProcessClassification": "Vaga Pontual",
    "countFinishDays": 17,
}
HOJE = date(2026, 12, 17)


class TestCiaDeTalentos:
    def test_interpreta_processo(self) -> None:
        [v] = cia_de_talentos.interpretar(json.dumps([ITEM_CT]), "https://busca", HOJE)
        assert v.id == "ciadetalentos:3220"
        assert (v.titulo, v.empresa, v.cidade, v.estado) == (
            "Estágio em Marketing | Botucatu- SP",
            "Empresa Exemplo",
            "Botucatu",
            "SP",
        )
        assert (v.contrato, v.prazo, v.link) == (
            "estagio",
            "2027-01-03",
            "https://vagas.ciadetalentos.com.br/hotsite/estagio3220",
        )
        assert v.descricao == (
            "Tipo de contratação: Estágio Superior. Local: Botucatu- SP. Programa: Vaga Pontual."
            " Você gosta de comunicação ?"
        )

    def test_encerrados_e_sem_codigo_ficam_de_fora(self) -> None:
        encerrado = ITEM_CT | {"opportunityId": 1, "countFinishDays": -24}
        sem_codigo = ITEM_CT | {"opportunityId": "None"}
        resposta = json.dumps([encerrado, sem_codigo, ITEM_CT])
        assert [v.id for v in cia_de_talentos.interpretar(resposta, "u", HOJE)] == ["ciadetalentos:3220"]

    def test_local_diverso_e_trainee(self) -> None:
        item = ITEM_CT | {
            "opportunityLocations": "Localidade: Diversas",
            "hiringType": "Trainee",
            "countFinishDays": "x",
            "opportunityHotsiteUrl": "None",
        }
        [v] = cia_de_talentos.interpretar(json.dumps([item]), "u", HOJE)
        assert (v.cidade, v.estado, v.contrato, v.prazo) == ("", "", "trainee", "")
        [medio] = cia_de_talentos.interpretar(
            json.dumps([ITEM_CT | {"hiringType": "Ensino Médio"}]), "u", HOJE
        )
        assert medio.contrato == "estagio"  # estágio de ensino médio
        assert v.link.startswith("https://www.atsglobe.com/")
        assert "Local:" not in v.descricao

    @pytest.mark.parametrize("resposta", ["<html></html>", '{"data": []}'])
    def test_resposta_mudou(self, resposta: str) -> None:
        with pytest.raises(PaginaMudou):
            cia_de_talentos.interpretar(resposta, "u", HOJE)

    def test_buscar_uma_vez_por_rodada(self) -> None:
        nav = NavegadorFalso({cia_de_talentos.BUSCA: json.dumps([ITEM_CT])})
        fonte = cia_de_talentos.FonteCiaDeTalentos(hoje=lambda: HOJE)
        assert len(fonte.buscar(nav, "auxiliar")) == 1
        assert fonte.buscar(nav, "recepcionista") == []
        assert nav.enviados == [(cia_de_talentos.BUSCA, {"locale": "pt"})]


PAGINA_PROGRAMA = (
    "<html><head><title>Trainee X 2027</title><script>var x=1;</script></head>"
    "<body><h1>Programa</h1><p>Pré-requisitos: formação entre 2024 e 2026; inglês avançado.</p></body></html>"
)


class TestPaginaDoPrograma:
    def processo(self, link: str, descricao: str = "Tipo de contratação: Trainee.") -> Vaga:
        [v] = cia_de_talentos.interpretar(json.dumps([ITEM_CT]), "u", HOJE)
        return replace(v, link=link, descricao=descricao)

    @pytest.mark.parametrize(
        ("link", "abre"),
        [
            ("https://www.ciadetalentos.com.br/traineehonda2027", True),
            ("https://traineesafra2027.ciadetalentos.com.br/", True),
            ("https://ciadetalentos.com.br/estagiogivaudan2027/", True),
            ("https://vagas.bettha.com/programa-estagio-shell-2027", False),  # site de outra empresa
            ("https://marketing.ciadetalentos.com/4jDqZ2q", True),  # link encurtado: vê o destino antes
            ("https://falsociadetalentos.com.br/x", False),
            ("http://www.ciadetalentos.com.br/x", False),
        ],
    )
    def test_quais_paginas_abrir(self, link: str, abre: bool) -> None:
        vaga = self.processo(link)
        assert cia_de_talentos.abrir_pagina(vaga) is abre

    def test_descricao_completa_nao_abre(self) -> None:
        vaga = self.processo("https://www.ciadetalentos.com.br/x", "texto " * 200)
        assert not cia_de_talentos.abrir_pagina(vaga)

    def test_junta_o_texto_da_pagina(self) -> None:
        vaga = self.processo("https://www.ciadetalentos.com.br/x")
        completa = cia_de_talentos.com_a_pagina(vaga, PAGINA_PROGRAMA)
        assert completa.descricao == (
            "Tipo de contratação: Trainee. Página do programa: Programa Pré-requisitos: formação entre"
            " 2024 e 2026; inglês avançado."
        )
        assert cia_de_talentos.com_a_pagina(vaga, "") == vaga

    def test_buscar_abre_a_pagina(self) -> None:
        link = "https://www.ciadetalentos.com.br/traineex"
        item = ITEM_CT | {"opportunityHotsiteUrl": link, "opportunityDescription": ""}
        nav = NavegadorFalso({cia_de_talentos.BUSCA: json.dumps([item]), link: PAGINA_PROGRAMA})
        [v] = cia_de_talentos.FonteCiaDeTalentos(hoje=lambda: HOJE).buscar(nav, "x")
        assert "inglês avançado" in v.descricao
        assert nav.pedidos == [link]

    def test_bloqueio_numa_pagina_fica_com_a_lista(self) -> None:
        link = "https://www.ciadetalentos.com.br/traineex"
        item = ITEM_CT | {"opportunityHotsiteUrl": link, "opportunityDescription": ""}

        class Bloqueia(NavegadorFalso):
            def pegar(self, url: str) -> str:
                self.pedidos.append(url)
                raise BloqueioDoSite("403")

        outro = "https://traineey.ciadetalentos.com.br/"
        itens = [
            item,
            item | {"opportunityId": 9},
            item | {"opportunityId": 10, "opportunityHotsiteUrl": outro},
        ]
        nav = Bloqueia({cia_de_talentos.BUSCA: json.dumps(itens)})
        vagas = cia_de_talentos.FonteCiaDeTalentos(hoje=lambda: HOJE).buscar(nav, "x")
        assert len(vagas) == 3
        assert nav.pedidos == [link, outro]  # o endereço bloqueado não é aberto de novo; os outros, sim

    def test_erro_de_rede_segue_para_a_proxima(self) -> None:
        link = "https://www.ciadetalentos.com.br/traineex"
        item = ITEM_CT | {"opportunityHotsiteUrl": link, "opportunityDescription": ""}

        class Falha(NavegadorFalso):
            def pegar(self, url: str) -> str:
                self.pedidos.append(url)
                raise ErroDeRede("caiu")

        nav = Falha({cia_de_talentos.BUSCA: json.dumps([item, item | {"opportunityId": 9}])})
        assert len(cia_de_talentos.FonteCiaDeTalentos(hoje=lambda: HOJE).buscar(nav, "x")) == 2
        assert nav.pedidos == [link, link]


class TestLinkEncurtado:
    LINK = "https://marketing.ciadetalentos.com/4tlcO6d"

    def buscar(self, destino: str) -> tuple[list[Vaga], NavegadorFalso]:
        item = ITEM_CT | {"opportunityHotsiteUrl": self.LINK, "opportunityDescription": ""}
        nav = NavegadorFalso(
            {cia_de_talentos.BUSCA: json.dumps([item]), destino: PAGINA_PROGRAMA},
            destinos={self.LINK: destino},
        )
        return cia_de_talentos.FonteCiaDeTalentos(hoje=lambda: HOJE).buscar(nav, "x"), nav

    def test_destino_no_site_abre(self) -> None:
        destino = "https://traineesamarco2027.ciadetalentos.com.br/"
        [v], nav = self.buscar(destino)
        assert "inglês avançado" in v.descricao and v.link == self.LINK
        assert nav.pedidos == [self.LINK, destino]

    def test_destino_em_outro_site_nao_abre(self) -> None:
        destino = "https://www.vli-logistica.com.br/trainee-2027/"
        [v], nav = self.buscar(destino)
        assert "Página do programa" not in v.descricao
        assert nav.pedidos == [self.LINK]
