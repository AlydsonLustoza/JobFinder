import pytest

from jobfinder.dominio.erros import PaginaMudou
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
        "pagina",
        [
            "<html>sem dados</html>",
            '<script id="__NEXT_DATA__">{"props": {}}</script>',
            '<script id="__NEXT_DATA__">não é json</script>',
            '<script id="__NEXT_DATA__">{"props":{"pageProps":{"initialJobList":{"data":5}}}}</script>',
        ],
    )
    def test_pagina_mudou(self, pagina: str) -> None:
        with pytest.raises(PaginaMudou):
            gupy.interpretar(pagina, "u")

    def test_buscar_monta_endereco(self) -> None:
        url = "https://portal.gupy.io/job-search/term=auxiliar%20administrativo"
        nav = NavegadorFalso({url: pagina_gupy([ITEM_GUPY])})
        assert len(gupy.FonteGupy().buscar(nav, "auxiliar administrativo")) == 1

    def test_filtro_de_modalidade(self) -> None:
        url = gupy.endereco("atendente", frozenset({"remoto", "hibrido"}))
        assert url == (
            "https://portal.gupy.io/job-search/term=atendente"
            "&workplaceTypes%5B%5D=hybrid&workplaceTypes%5B%5D=remote"
        )
        nav = NavegadorFalso({url: pagina_gupy([ITEM_GUPY])})
        assert len(gupy.FonteGupy().buscar(nav, "atendente", frozenset({"remoto", "hibrido"}))) == 1

    def test_pagina(self) -> None:
        assert gupy.endereco("atendente", pagina=1).endswith("term=atendente")
        assert gupy.endereco("atendente", frozenset({"remoto"}), 2).endswith("remote&page=2")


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
        url = n99jobs.endereco("atendente", frozenset({"remoto"}))
        assert url.endswith("search%5Bterm%5D=atendente&search%5Bacting_mode%5D%5B%5D=remote")
        nav = NavegadorFalso({url: PAGINA_99JOBS})
        assert len(n99jobs.Fonte99jobs().buscar(nav, "atendente", frozenset({"remoto"}))) == 1

    def test_pagina(self) -> None:
        assert n99jobs.endereco("atendente", pagina=3).endswith("term%5D=atendente&page=3")


def test_fontes_cadastradas() -> None:
    assert set(criar_fontes()) == {"gupy", "99jobs"}
