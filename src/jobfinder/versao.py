"""Versão do JobFinder: a data em que saiu (AAAA.MM.DD; uma segunda versão no mesmo dia ganha .2).

O número fica num lugar só, o ``version`` do ``pyproject.toml``. O ``jf.py`` roda direto da pasta do
projeto (sem instalar o pacote), então o arquivo é lido primeiro; instalado sem o projeto ao lado, vale
o número gravado na instalação. O que mudou em cada versão está em ``MUDANCAS.md``.
"""

import tomllib
from functools import cache
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

PYPROJECT = Path(__file__).resolve().parents[2] / "pyproject.toml"


@cache
def versao() -> str:
    try:
        projeto = tomllib.loads(PYPROJECT.read_text(encoding="utf-8")).get("project", {})
        numero = projeto.get("version") if projeto.get("name") == "jobfinder" else None
        if isinstance(numero, str) and numero:
            return numero
    except (OSError, tomllib.TOMLDecodeError):
        pass
    try:
        return version("jobfinder")
    except PackageNotFoundError:
        return "desconhecida"
