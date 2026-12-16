"""Robô da Gupy: a busca pública do portal (portal.gupy.io).

Usa o endereço de dados que a própria página de busca do portal chama
(portal.gupy.io/api/job-search/jobs; decisão do usuário em 2026-12-16, ideia do career-ops): 100 vagas
por pedido, contra 12 da página, com os mesmos campos (descrição, contrato, modalidade, datas, PcD) e as
mais novas primeiro. Sem login. O robots.txt do portal libera tudo. Filtros: jobName (o cargo, buscado
no título), workplaceType (modalidades separadas por vírgula) e state (estado por extenso, ex.:
Pernambuco). O private-api da Gupy continua proibido.
"""

import json
from collections.abc import Mapping
from typing import Any
from urllib.parse import quote

from jobfinder.contratos import Navegador
from jobfinder.dominio.candidatura import nome_da_empresa
from jobfinder.dominio.erros import PaginaMudou
from jobfinder.dominio.filtros import SEM_RECORTE, Recorte
from jobfinder.dominio.texto import limpar, texto_de_html, uf
from jobfinder.dominio.vaga import Vaga

NOME = "gupy"
BUSCA = "https://portal.gupy.io/api/job-search/jobs?jobName={termo}"
POR_PAGINA = 100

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
        empresa=nome_da_empresa(_texto(item.get("careerPageName")), _texto(item.get("name"))),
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


def endereco(termo: str, modalidades: frozenset[str] = frozenset(), pagina: int = 1, estado: str = "") -> str:
    """Endereço da busca: modalidades em workplaceType (separadas por vírgula), estado por extenso em
    state, POR_PAGINA vagas por pedido (offset = onde a página começa)."""
    filtro = ",".join(_FILTRO[m] for m in sorted(modalidades) if m in _FILTRO)
    return (
        BUSCA.format(termo=quote(termo))
        + (f"&workplaceType={filtro}" if filtro else "")
        + (f"&state={quote(estado)}" if estado else "")
        + f"&limit={POR_PAGINA}&offset={(pagina - 1) * POR_PAGINA}"
    )


def interpretar(resposta: str, pagina_busca: str) -> list[Vaga]:
    """Extrai as vagas da resposta (JSON) da busca. Função pura (sem rede)."""
    try:
        lista = json.loads(resposta)["data"]
    except (json.JSONDecodeError, KeyError, TypeError) as e:
        raise PaginaMudou("A busca da Gupy mudou: a resposta não traz a lista de vagas (data).") from e
    if not isinstance(lista, list):
        raise PaginaMudou("A busca da Gupy mudou: a lista de vagas veio num formato inesperado.")
    return [
        _vaga(item, pagina_busca)
        for item in lista
        if isinstance(item, Mapping) and item.get("id") not in (None, "")  # sem código, não dá para guardar
    ]


class FonteGupy:
    nome = NOME
    filtra_estado = True

    def buscar(
        self,
        navegador: Navegador,
        termo: str,
        recorte: Recorte = SEM_RECORTE,
        pagina: int = 1,
    ) -> list[Vaga]:
        url = endereco(termo, recorte.modalidades, pagina, recorte.estado)
        return interpretar(navegador.pegar(url), url)
