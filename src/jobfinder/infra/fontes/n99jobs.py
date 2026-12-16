"""Robô da 99jobs: página pública de busca (www.99jobs.com/opportunities/filtered_search).

Cada vaga é um cartão <a class="opportunity-card"> com título (às vezes cortado com "..."),
nível, modalidade, cidade/UF e empresa. Não traz descrição, contrato nem data de publicação.
Páginas seguintes: &page=N.
"""

import html
import re
from urllib.parse import quote, urlsplit, urlunsplit

from jobfinder.contratos import Navegador
from jobfinder.dominio.erros import PaginaMudou
from jobfinder.dominio.texto import texto_de_html, uf
from jobfinder.dominio.vaga import Vaga

NOME = "99jobs"
BUSCA = "https://www.99jobs.com/opportunities/filtered_search?search%5Bterm%5D={termo}"
MODALIDADE = {
    "remoto": "remoto", "home office": "remoto", "híbrido": "hibrido", "hibrido": "hibrido",
    "presencial": "presencial",
}  # fmt: skip
_FILTRO = {"remoto": "remote", "hibrido": "hybrid", "presencial": "presential"}
_CARTAO = re.compile(r'<a class="opportunity-card" href="([^"]+)">(.*?)</a>', re.S)
_TITULO = re.compile(r"<h1>(.*?)</h1>", re.S)
_LOCAL = re.compile(r'class="opportunity-address".*?<p>(.*?)</p>', re.S)
_MODO = re.compile(r'opportunity-label-acting-mode">(.*?)</span>', re.S)
_NIVEL = re.compile(r'opportunity-label-level">(.*?)</span>', re.S)
_EMPRESA = re.compile(r'class="opportunity-company-infos">\s*<h2>(.*?)</h2>', re.S)
_NUMERO = re.compile(r"/(\d+)-")


def _primeiro(padrao: re.Pattern[str], bloco: str) -> str:
    achado = padrao.search(bloco)
    return texto_de_html(achado.group(1)) if achado else ""


def sem_rastreio(link: str) -> str:
    """Tira os parâmetros utm_* do link, para a mesma vaga não aparecer duas vezes."""
    partes = urlsplit(html.unescape(link))
    return urlunsplit((partes.scheme, partes.netloc, partes.path, "", ""))


def titulo_pelo_link(link: str) -> str:
    """O título do cartão pode vir cortado; o endereço traz o título inteiro (sem acentos)."""
    ultimo = urlsplit(link).path.rstrip("/").split("/")[-1]
    return re.sub(r"^\d+-", "", ultimo).replace("-", " ").strip().capitalize()


def endereco(termo: str, modalidades: frozenset[str] = frozenset(), pagina: int = 1) -> str:
    """Endereço da busca; cada modalidade vira um filtro search[acting_mode][] do site."""
    filtros = "".join(
        f"&search%5Bacting_mode%5D%5B%5D={_FILTRO[m]}" for m in sorted(modalidades) if m in _FILTRO
    )
    return BUSCA.format(termo=quote(termo)) + filtros + (f"&page={pagina}" if pagina > 1 else "")


def interpretar(pagina: str, pagina_busca: str) -> list[Vaga]:
    """Extrai as vagas do HTML da página de busca. Função pura (sem rede)."""
    if "opportunities-list" not in pagina:
        raise PaginaMudou("A página da 99jobs mudou: não encontrei a lista de vagas.")
    vagas: list[Vaga] = []
    for link_bruto, bloco in _CARTAO.findall(pagina):
        link = sem_rastreio(link_bruto)
        titulo = _primeiro(_TITULO, bloco)
        if titulo.endswith("..."):
            titulo = titulo_pelo_link(link)
        cidade, _, estado = _primeiro(_LOCAL, bloco).partition(",")
        modo = _primeiro(_MODO, bloco).lower()
        numero = _NUMERO.search(urlsplit(link).path)
        vagas.append(
            Vaga(
                id=f"99jobs:{numero.group(1) if numero else link}",
                fonte=NOME,
                titulo=titulo,
                empresa=_primeiro(_EMPRESA, bloco),
                link=link,
                pagina_busca=pagina_busca,
                cidade=cidade.strip(),
                estado=uf(estado),
                modalidade=MODALIDADE.get(modo, modo),
                nivel=_primeiro(_NIVEL, bloco),
            )
        )
    return vagas


class Fonte99jobs:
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
