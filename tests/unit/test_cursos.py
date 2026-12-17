"""Áreas de curso pela Cine Brasil 2018 (INEP/MEC), no nível da área específica (2026-12-17)."""

import pytest

from jobfinder.dominio.cine_brasil import AREAS_ESPECIFICAS, ROTULOS
from jobfinder.dominio.cursos import area_correlata, areas_do_curso, mesmo_curso


def test_tabela_da_cine_brasil() -> None:
    assert len(ROTULOS) == 334
    assert all(len(c) == 7 and c[:3] in AREAS_ESPECIFICAS for c in ROTULOS.values())
    assert ROTULOS["biblioteconomia"] == "0322B01"


def test_mesmo_curso() -> None:
    assert mesmo_curso("administracao", "administracao de empresas")
    assert not mesmo_curso("psicologia", "administracao")
    assert not mesmo_curso("", "administracao")


@pytest.mark.parametrize(
    ("curso", "areas"),
    [
        ("biblioteconomia", {"032"}),
        ("arquivologia", {"032"}),
        ("ciencia da computacao", {"061"}),
        ("tecnologia da informacao", {"061"}),  # nome comum, não é rótulo
        ("engenharia civil", {"073"}),
        ("administracao de empresas", {"041"}),  # palavras do rótulo "administracao"
        ("psicologia", {"031"}),  # não pega "psicologia formação de professor" (011)
        ("ciencias contabeis", {"041"}),
        ("curso inexistente", set()),
    ],
)
def test_areas_do_curso(curso: str, areas: set[str]) -> None:
    assert areas_do_curso(curso) == areas


@pytest.mark.parametrize(
    ("pedidos", "da_pessoa", "correlata"),
    [
        # Biblioteconomia não é correlata de computação, TI nem engenharia
        (["ciencia da computacao", "sistemas de informacao"], "biblioteconomia", False),
        (["tecnologia da informacao"], "biblioteconomia", False),
        (["engenharia de producao"], "biblioteconomia", False),
        (["engenharias"], "biblioteconomia", False),
        (["arquivologia"], "biblioteconomia", True),
        (["jornalismo"], "biblioteconomia", True),  # mesma área específica (032)
        (["ciencias contabeis", "direito"], "administracao", True),
        (["curso inexistente"], "biblioteconomia", None),  # curso pedido fora da Cine Brasil
        (["ciencia da computacao"], "curso inexistente", None),  # curso da pessoa fora
    ],
)
def test_area_correlata(pedidos: list[str], da_pessoa: str, correlata: bool | None) -> None:
    assert area_correlata(pedidos, da_pessoa) is correlata
