"""Robô da Gupy: página pública de busca do portal (portal.gupy.io).

A página traz as vagas em formato de dados, no bloco __NEXT_DATA__
(props.pageProps.initialJobList.data), 12 por página (&page=N para as seguintes),
e nunca os endereços internos da Gupy.
"""

import json
import re
from collections.abc import Mapping
from typing import Any
from urllib.parse import quote

from jobfinder.contratos import Navegador
from jobfinder.dominio.erros import PaginaMudou
from jobfinder.dominio.texto import limpar, texto_de_html, uf
from jobfinder.dominio.vaga import Vaga

NOME = "gupy"
BUSCA = "https://portal.gupy.io/job-search/term={termo}"
_DADOS = re.compile(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)

MODALIDADE = {"remote": "remoto", "hybrid": "hibrido", "on-site": "presencial"}
_FILTRO = {nosso: deles for deles, nosso in MODALIDADE.items()}
CONTRATO = {
    "vacancy_type_effective": "CLT",
    "vacancy_legal_entity": "PJ",
    "vacancy_type_internship": "estagio",
    "vacancy_type_apprentice": "aprendiz",
    "vacancy_type_temporary": "temporario",
    "vacancy_type_autonomous": "autonomo",
    "vacancy_type_freelancer": "autonomo",
    "vacancy_type_associate": "cooperado",
    "vacancy_type_talent_pool": "banco_de_talentos",
    "vacancy_type_trainee": "trainee",
    "vacancy_type_lecturer": "professor",
    "vacancy_type_summer": "estagio_de_ferias",
}


def _texto(valor: object) -> str:
    return limpar(valor if isinstance(valor, str) else None)


def _vaga(item: Mapping[str, Any], pagina_busca: str) -> Vaga:
    tipo = _texto(item.get("type"))
    modo = _texto(item.get("workplaceType"))
    pcd = item.get("disabilities")
    return Vaga(
        id=f"gupy:{item.get('id')}",
        fonte=NOME,
        titulo=_texto(item.get("name")),
        empresa=_texto(item.get("careerPageName")),
        link=_texto(item.get("jobUrl")),
        pagina_busca=pagina_busca,
        cidade=_texto(item.get("city")),
        estado=uf(_texto(item.get("state"))),
        modalidade=MODALIDADE.get(modo, modo),
        contrato=CONTRATO.get(tipo, tipo),
        publicada_em=_texto(item.get("publishedDate"))[:10],
        prazo=_texto(item.get("applicationDeadline"))[:10],
        pcd=pcd if isinstance(pcd, bool) else None,
        descricao=texto_de_html(item.get("description") if isinstance(item.get("description"), str) else ""),
    )


def endereco(termo: str, modalidades: frozenset[str] = frozenset(), pagina: int = 1) -> str:
    """Endereço da busca; cada modalidade vira um filtro workplaceTypes[] do site."""
    filtros = "".join(f"&workplaceTypes%5B%5D={_FILTRO[m]}" for m in sorted(modalidades) if m in _FILTRO)
    return BUSCA.format(termo=quote(termo)) + filtros + (f"&page={pagina}" if pagina > 1 else "")


def interpretar(pagina: str, pagina_busca: str) -> list[Vaga]:
    """Extrai as vagas do HTML da página de busca. Função pura (sem rede)."""
    achado = _DADOS.search(pagina)
    if not achado:
        raise PaginaMudou("A página da Gupy mudou: não encontrei o bloco de dados (__NEXT_DATA__).")
    try:
        dados = json.loads(achado.group(1))
        lista = dados["props"]["pageProps"]["initialJobList"]["data"]
    except (json.JSONDecodeError, KeyError, TypeError) as e:
        raise PaginaMudou("A página da Gupy mudou: não encontrei a lista de vagas (initialJobList).") from e
    if not isinstance(lista, list):
        raise PaginaMudou("A página da Gupy mudou: a lista de vagas veio num formato inesperado.")
    return [_vaga(item, pagina_busca) for item in lista if isinstance(item, Mapping)]


class FonteGupy:
    nome = NOME

    def buscar(
        self,
        navegador: Navegador,
        termo: str,
        modalidades: frozenset[str] = frozenset(),
        pagina: int = 1,
    ) -> list[Vaga]:
        url = endereco(termo, modalidades, pagina)
        return interpretar(navegador.pegar(url), url)
