"""Configuração do JobFinder, na seção [tool.jobfinder] do pyproject.toml da raiz do projeto.

Sem o arquivo ou sem a seção, valem os padrões seguros (ex.: limite de uma busca por dia ligado).
"""

import tomllib
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Any

from jobfinder.dominio.erros import EntradaInvalida


@dataclass(frozen=True, slots=True)
class Configuracao:
    # Uma rodada de busca por dia, por fonte e por pessoa. Desligar só durante o desenvolvimento.
    limite_diario: bool = True


def de_mapa(dados: dict[str, Any]) -> Configuracao:
    conhecidas = {f.name for f in fields(Configuracao)}
    desconhecidas = set(dados) - conhecidas
    if desconhecidas:
        raise EntradaInvalida(f"Opção desconhecida em [tool.jobfinder]: {', '.join(sorted(desconhecidas))}.")
    limite = dados.get("limite_diario", True)
    if not isinstance(limite, bool):
        raise EntradaInvalida("Em [tool.jobfinder], limite_diario precisa ser true ou false.")
    return Configuracao(limite_diario=limite)


def ler_configuracao(raiz: Path) -> Configuracao:
    arquivo = raiz / "pyproject.toml"
    if not arquivo.exists():
        return Configuracao()
    try:
        with arquivo.open("rb") as f:
            dados = tomllib.load(f)
    except tomllib.TOMLDecodeError as e:
        raise EntradaInvalida(f"O pyproject.toml tem um erro de formato: {e}") from e
    secao = dados.get("tool", {}).get("jobfinder", {})
    if not isinstance(secao, dict):
        raise EntradaInvalida("[tool.jobfinder] precisa ser uma seção de opções.")
    return de_mapa(secao)
