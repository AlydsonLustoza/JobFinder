"""Robôs de busca de vagas. Só entram aqui plataformas que não proíbem robôs
(termos de uso e robots.txt conferidos; tabela na seção 7.3 do plano)."""

from jobfinder.contratos import FonteDeVagas
from jobfinder.infra.fontes.gupy import FonteGupy
from jobfinder.infra.fontes.n99jobs import Fonte99jobs


def criar_fontes() -> dict[str, FonteDeVagas]:
    fontes: list[FonteDeVagas] = [FonteGupy(), Fonte99jobs()]
    return {f.nome: f for f in fontes}
