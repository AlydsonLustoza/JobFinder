"""Configuração do JobFinder, na seção [tool.jobfinder] do pyproject.toml da raiz do projeto.

Sem o arquivo ou sem a seção, valem os padrões seguros (ex.: limite de uma busca por dia ligado).
"""

import tomllib
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Any

from jobfinder.dominio.erros import EntradaInvalida

MAXIMO_DE_PAGINAS = 5
PAGINAS_PADRAO = 3


@dataclass(frozen=True, slots=True)
class Configuracao:
    # Uma rodada de busca por dia, por fonte e por pessoa. Desligar só durante o desenvolvimento.
    limite_diario: bool = True
    # Páginas lidas por cargo em cada site (decisão do usuário em 2026-12-15; antes era 1).
    paginas_por_cargo: int = PAGINAS_PADRAO


def de_mapa(dados: dict[str, Any]) -> Configuracao:
    conhecidas = {f.name for f in fields(Configuracao)}
    desconhecidas = set(dados) - conhecidas
    if desconhecidas:
        raise EntradaInvalida(f"Opção desconhecida em [tool.jobfinder]: {', '.join(sorted(desconhecidas))}.")
    limite = dados.get("limite_diario", True)
    if not isinstance(limite, bool):
        raise EntradaInvalida("Em [tool.jobfinder], limite_diario precisa ser true ou false.")
    paginas = dados.get("paginas_por_cargo", PAGINAS_PADRAO)
    if isinstance(paginas, bool) or not isinstance(paginas, int) or not 1 <= paginas <= MAXIMO_DE_PAGINAS:
        raise EntradaInvalida(
            f"Em [tool.jobfinder], paginas_por_cargo precisa ser um número de 1 a {MAXIMO_DE_PAGINAS}."
        )
    return Configuracao(limite_diario=limite, paginas_por_cargo=paginas)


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
