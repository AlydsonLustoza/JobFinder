"""Lê a lista de municípios do IBGE guardada no pacote (jobfinder/dados/municipios.csv)."""

from functools import cache
from importlib.resources import files

from jobfinder.dominio.municipios import Municipios, ler_municipios


@cache
def carregar_municipios() -> Municipios:
    return ler_municipios(files("jobfinder.dados").joinpath("municipios.csv").read_text(encoding="utf-8"))
