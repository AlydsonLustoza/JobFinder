import re
from datetime import date

from jobfinder.versao import versao


def test_versao_e_uma_data() -> None:
    """AAAA.MM.DD, e .2, .3... para outra versão no mesmo dia (MUDANCAS.md)."""
    m = re.fullmatch(r"(\d{4})\.(\d{2})\.(\d{2})(?:\.\d+)?", versao())
    assert m, versao()
    date(int(m[1]), int(m[2]), int(m[3]))  # data que existe
