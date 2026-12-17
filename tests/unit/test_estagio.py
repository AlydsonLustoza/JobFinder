"""Nível do estágio (médio, técnico, superior) contra o que a pessoa está cursando (2026-12-17)."""

import pytest

from jobfinder.dominio.estagio import estudo_do_perfil, motivo_de_descarte, niveis_do_estagio
from jobfinder.dominio.vaga import Vaga


def vaga(titulo: str, descricao: str = "", contrato: str = "estagio") -> Vaga:
    return Vaga(
        "x:1", "x", titulo, "Empresa", "https://x", "https://x", contrato=contrato, descricao=descricao
    )


@pytest.mark.parametrize(
    ("titulo", "descricao", "niveis"),
    [
        ("Estágio de Nível Médio", "", {"medio"}),
        ("Estágio Ensino Médio - Administrativo", "", {"medio"}),
        ("Estágio Técnico em Enfermagem", "", {"tecnico"}),
        ("Estágio Superior em Marketing", "", {"superior"}),
        ("Estagiário Administrativo", "Requisitos: cursando ensino médio.", {"medio"}),
        ("Estágio", "Para estudantes de nível médio, técnico ou superior.", {"medio", "tecnico", "superior"}),
        ("Estágio", "Estudantes do ensino médio e técnico.", {"medio", "tecnico"}),
        ("Estágio em RH", "Cursando graduação em Administração.", {"superior"}),
        ("Programa de Estágio 2027", "Para universitários com formatura em 2028.", {"superior"}),
        # descrição escrita pelos robôs do CIEE e da Cia de Talentos
        ("Estágio - Administrativa", "Tipo de vaga: Estágio. Nível de ensino: ensino médio.", {"medio"}),
        ("Estágio - Saúde - TÉC.", "Nível de ensino: ensino técnico.", {"tecnico"}),
        ("Estágio - Design", "Nível de ensino: educação superior.", {"superior"}),
        ("Programa X", "Tipo de contratação: Ensino Médio.", {"medio"}),
        ("Estágio em Marketing", "", set()),  # não diz o nível: a IA decide
        ("Estágio", "Ensino médio completo e boa comunicação.", set()),  # escolaridade, não o nível
    ],
)
def test_niveis_do_estagio(titulo: str, descricao: str, niveis: set[str]) -> None:
    assert niveis_do_estagio(vaga(titulo, descricao)) == niveis


def test_vaga_que_nao_e_estagio_fica_de_fora() -> None:
    assert niveis_do_estagio(vaga("Auxiliar Administrativo", "Cursando ensino médio.", "CLT")) == frozenset()


@pytest.mark.parametrize(
    ("nivel", "estudo"),
    [
        ("medio_incompleto", "medio"),
        ("tecnico", "tecnico"),
        ("superior_cursando", "superior"),
        ("superior", ""),
    ],
)
def test_estudo_do_perfil(nivel: str, estudo: str) -> None:
    assert estudo_do_perfil({"escolaridade": {"nivel": nivel}}) == estudo
    assert estudo_do_perfil({}) == ""


def test_motivo_de_descarte() -> None:
    medio = vaga("Estágio de Nível Médio")
    assert (
        motivo_de_descarte(medio, "superior") == "estágio de nível médio, e a pessoa está no nível superior"
    )
    assert motivo_de_descarte(medio, "medio") is None
    assert motivo_de_descarte(medio, "") is None  # perfil sem nível de estudo claro
    assert motivo_de_descarte(vaga("Estágio em Marketing"), "superior") is None  # vaga não diz
    varios = vaga("Estágio", "Estudantes de nível técnico ou médio.")
    assert motivo_de_descarte(varios, "superior") == (
        "estágio de nível médio ou nível técnico, e a pessoa está no nível superior"
    )
