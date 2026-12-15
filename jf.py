"""Atalho: `python jf.py <comando>` roda a linha de comando do JobFinder (src/jobfinder/cli.py).

Funciona mesmo sem instalar o pacote; as dependências precisam estar no Python usado
(o ambiente do projeto é o .venv criado por `uv sync`; ali o comando também existe como `jf`).
"""

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ / "src"))

from jobfinder.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main(raiz=RAIZ))
