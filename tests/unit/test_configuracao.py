from datetime import date
from pathlib import Path

import pytest

from jobfinder.dominio.controle import EstadoFonte, motivo_para_pular
from jobfinder.dominio.erros import EntradaInvalida
from jobfinder.infra.configuracao import Configuracao, ler_configuracao

HOJE = date(2026, 12, 15)


def escrever(tmp_path: Path, texto: str) -> Path:
    (tmp_path / "pyproject.toml").write_text(texto, encoding="utf-8")
    return tmp_path


def test_sem_arquivo_vale_o_padrao_seguro(tmp_path: Path) -> None:
    assert ler_configuracao(tmp_path) == Configuracao(limite_diario=True)


def test_sem_secao_vale_o_padrao_seguro(tmp_path: Path) -> None:
    assert ler_configuracao(escrever(tmp_path, "[project]\nname = 'x'\n")).limite_diario is True


def test_paginas_por_cargo(tmp_path: Path) -> None:
    assert ler_configuracao(tmp_path).paginas_por_cargo == 3
    assert (
        ler_configuracao(escrever(tmp_path, "[tool.jobfinder]\npaginas_por_cargo = 1\n")).paginas_por_cargo
        == 1
    )


def test_limite_desligado(tmp_path: Path) -> None:
    assert (
        ler_configuracao(escrever(tmp_path, "[tool.jobfinder]\nlimite_diario = false\n")).limite_diario
        is False
    )


@pytest.mark.parametrize(
    "texto",
    [
        '[tool.jobfinder]\nlimite_diario = "nao"\n',
        "[tool.jobfinder]\noutra = 1\n",
        "[tool.jobfinder\n",
        "[tool]\njobfinder = 3\n",
        "[tool.jobfinder]\npaginas_por_cargo = 0\n",
        "[tool.jobfinder]\npaginas_por_cargo = 6\n",
        "[tool.jobfinder]\npaginas_por_cargo = true\n",
        '[tool.jobfinder]\npaginas_por_cargo = "2"\n',
    ],
)
def test_configuracao_invalida(tmp_path: Path, texto: str) -> None:
    with pytest.raises(EntradaInvalida):
        ler_configuracao(escrever(tmp_path, texto))


def test_sem_limite_diario_roda_de_novo_no_mesmo_dia() -> None:
    estado = EstadoFonte(ultima_rodada="2026-12-15")
    assert motivo_para_pular(estado, HOJE, limite_diario=False) is None


def test_sem_limite_diario_bloqueio_e_robots_continuam_valendo() -> None:
    assert motivo_para_pular(EstadoFonte(bloqueada_em="2026-12-15"), HOJE, limite_diario=False)
    assert motivo_para_pular(EstadoFonte(desligada="2026-12-01"), HOJE, limite_diario=False)
