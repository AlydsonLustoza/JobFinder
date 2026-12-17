import pytest

from jobfinder.dominio.erros import PaginaMudou
from jobfinder.dominio.filtros import Recorte
from jobfinder.infra.fontes import criar_fontes, gupy, n99jobs
from tests.conftest import ITEM_GUPY, PAGINA_99JOBS, NavegadorFalso, pagina_gupy


class TestGupy:
    def test_interpreta_vaga(self) -> None:
        [v] = gupy.interpretar(pagina_gupy([ITEM_GUPY]), "https://busca")
        assert v.id == "gupy:101"
        assert (v.titulo, v.empresa, v.cidade, v.estado) == (
            "Auxiliar Administrativo",
            "Empresa Exemplo",
            "Recife",
            "PE",
        )
        assert (v.modalidade, v.contrato) == ("remoto", "CLT")
        assert (v.publicada_em, v.prazo) == ("2026-12-15", "2027-01-15")
        assert v.descricao == "Atender clientes & organizar documentos."
        assert v.pcd is True
        assert v.pagina_busca == "https://busca"

    def test_tipo_desconhecido_fica_como_veio(self) -> None:
        item = ITEM_GUPY | {"type": "vacancy_type_novo", "workplaceType": "outro", "description": None}
        [v] = gupy.interpretar(pagina_gupy([item]), "u")
        assert (v.contrato, v.modalidade, v.descricao) == ("vacancy_type_novo", "outro", "")

    @pytest.mark.parametrize(
        "resposta",
        ["<html>sem dados</html>", '{"pagination": {}}', '{"data": 5}', "[]"],
    )
    def test_resposta_mudou(self, resposta: str) -> None:
        with pytest.raises(PaginaMudou):
            gupy.interpretar(resposta, "u")

    def test_vaga_sem_codigo_fica_de_fora(self) -> None:
        sem_codigo = {k: v for k, v in ITEM_GUPY.items() if k != "id"}
        assert [v.id for v in gupy.interpretar(pagina_gupy([sem_codigo, ITEM_GUPY]), "u")] == ["gupy:101"]

    def test_buscar_monta_endereco(self) -> None:
        url = (
            "https://portal.gupy.io/api/job-search/jobs?jobName=auxiliar%20administrativo&limit=100&offset=0"
        )
        nav = NavegadorFalso({url: pagina_gupy([ITEM_GUPY])})
        [v] = gupy.FonteGupy().buscar(nav, "auxiliar administrativo")
        assert v.pagina_busca == url

    def test_filtros_e_pagina(self) -> None:
        inicio = "https://portal.gupy.io/api/job-search/jobs?jobName=atendente"
        assert gupy.endereco("atendente") == inicio + "&limit=100&offset=0"
        assert gupy.endereco("atendente", frozenset({"remoto", "hibrido"}), 2) == (
            inicio + "&workplaceType=hybrid,remote&limit=100&offset=100"
        )
        assert gupy.endereco("atendente", frozenset({"presencial"}), 3, "São Paulo") == (
            inicio + "&workplaceType=on-site&state=S%C3%A3o%20Paulo&limit=100&offset=200"
        )


class Test99jobs:
    def test_interpreta_cartao(self) -> None:
        [v] = n99jobs.interpretar(PAGINA_99JOBS, "https://busca")
        assert v.id == "99jobs:555"
        assert v.link == "https://99jobs.com/empresa-x/jobs/555-assistente-de-atendimento-ao-cliente"
        assert v.titulo == "Assistente de atendimento ao cliente"  # título cortado: vem do link
        assert (v.empresa, v.cidade, v.estado) == ("EMPRESA X LTDA", "Campinas", "SP")
        assert (v.modalidade, v.nivel) == ("hibrido", "Assistente")
        assert (v.descricao, v.contrato, v.publicada_em) == ("", "", "")

    def test_titulo_inteiro_e_mantido(self) -> None:
        pagina = PAGINA_99JOBS.replace("Assistente de Atendimento ao...", "Assistente Júnior")
        [v] = n99jobs.interpretar(pagina, "u")
        assert v.titulo == "Assistente Júnior"

    def test_lista_vazia(self) -> None:
        assert n99jobs.interpretar('<div class="opportunities-list"></div>', "u") == []

    def test_pagina_mudou(self) -> None:
        with pytest.raises(PaginaMudou):
            n99jobs.interpretar("<html></html>", "u")

    def test_buscar_monta_endereco(self) -> None:
        url = "https://www.99jobs.com/opportunities/filtered_search?search%5Bterm%5D=atendente"
        nav = NavegadorFalso({url: PAGINA_99JOBS})
        assert len(n99jobs.Fonte99jobs().buscar(nav, "atendente")) == 1

    def test_filtro_de_modalidade(self) -> None:
        remoto = Recorte(frozenset({"remoto"}))
        url = n99jobs.endereco("atendente", remoto)
        assert url.endswith("search%5Bterm%5D=atendente&search%5Bacting_mode%5D%5B%5D=remote")
        nav = NavegadorFalso({url: PAGINA_99JOBS})
        assert len(n99jobs.Fonte99jobs().buscar(nav, "atendente", remoto)) == 1

    def test_filtro_de_estado_e_cidades(self) -> None:
        recorte = Recorte(frozenset({"presencial"}), "Pernambuco", ("jaboatao dos guararapes", "recife"))
        assert n99jobs.endereco("atendente", recorte, 2).endswith(
            "&search%5Bacting_mode%5D%5B%5D=presential&search%5Bstate%5D=18"
            "&search%5Bcity%5D%5B%5D=jaboatao%20dos%20guararapes&search%5Bcity%5D%5B%5D=recife&page=2"
        )
        # estado desconhecido: sem estado e sem cidades (cidade sozinha não filtra)
        assert "city" not in n99jobs.endereco("a", Recorte(estado="Tucumán", cidades=("x",)))
        assert len(n99jobs.ESTADO) == 27  # os 26 estados e o DF

    def test_filtro_pcd(self) -> None:
        assert n99jobs.endereco("a", Recorte(so_pcd=True)).endswith("&search%5Bpcd%5D=true")
        assert "pcd" not in n99jobs.endereco("a")

    def test_niveis_do_site(self) -> None:
        tipos_de_cargo = [6, 7, 8, 9, 16, 20, 23, 24, 25]
        assert n99jobs.niveis_do_site(frozenset(), frozenset()) == []
        junior_clt = n99jobs.niveis_do_site(frozenset({"junior"}), frozenset({"CLT"}))
        assert junior_clt == sorted([*tipos_de_cargo, 4, 10])
        assert 3 in n99jobs.niveis_do_site(frozenset({"junior"}), frozenset({"CLT", "estagio"}))
        assert 3 in n99jobs.niveis_do_site(frozenset({"estagio"}), frozenset({"CLT"}))
        senior = n99jobs.niveis_do_site(frozenset({"senior"}), frozenset({"PJ"}))
        assert {12, 13, 14, 15, 17, 18, 21, 22, 5, 19} <= set(senior) and 10 not in senior
        so_contrato = n99jobs.niveis_do_site(frozenset(), frozenset({"CLT"}))
        assert {10, 11, 12} <= set(so_contrato) and not {1, 2, 3, 5, 19} & set(so_contrato)
        url = n99jobs.endereco("a", Recorte(niveis=frozenset({"junior"}), regimes=frozenset({"CLT"})))
        assert url.count("opportunity_level_ids") == len(junior_clt)

    def test_pagina(self) -> None:
        assert n99jobs.endereco("atendente", pagina=3).endswith("term%5D=atendente&page=3")


def test_fontes_cadastradas() -> None:
    assert set(criar_fontes()) == {"gupy", "99jobs", "ciee", "ciadetalentos"}
