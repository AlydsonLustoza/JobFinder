"""Robô da 99jobs: página pública de busca (www.99jobs.com/opportunities/filtered_search).

Cada vaga é um cartão <a class="opportunity-card"> com título (às vezes cortado com "..."),
nível, modalidade, cidade/UF e empresa. Não traz descrição, contrato nem data de publicação.
Páginas seguintes: &page=N. Não há endereço de dados (a busca em .json volta para a página inicial).

Filtros do formulário (verificados em 2026-12-16), todos em search[...]:
- acting_mode[]: remote, hybrid, presential;
- state: código do site (um estado por busca; a lista mistura províncias argentinas com a mesma sigla,
  por isso a tabela é pelo nome);
- city[]: nome da cidade, sem diferença de acento ou maiúscula; vale com o estado;
- opportunity_level_ids[]: o "nível" do cartão, um por vaga, que mistura senioridade (Júnior, Sênior),
  tipo de contrato (Estágio, Freelancer) e tipo de cargo (Assistente, Auxiliar). Usado para tirar os
  níveis que o perfil não aceita; os de tipo de cargo ficam sempre.
- pcd=true: só vagas abertas a PcD; usado só quando a pessoa pede vagas afirmativas
  (vagas_afirmativas no perfil), porque PcD pode se candidatar a qualquer vaga;
- category_ids[] (área): não usado, a área não existe no perfil (no teste, a área "RH e
  Administração" trouxe zero vagas).
"""

import html
import re
from urllib.parse import quote, urlsplit, urlunsplit

from jobfinder.contratos import Navegador
from jobfinder.dominio.erros import PaginaMudou
from jobfinder.dominio.filtros import SEM_RECORTE, Recorte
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


ESTADO = {
    "Acre": 2, "Alagoas": 3, "Amapá": 4, "Amazonas": 5, "Bahia": 6, "Ceará": 7, "Distrito Federal": 8,
    "Espírito Santo": 9, "Goiás": 10, "Maranhão": 11, "Mato Grosso": 12, "Mato Grosso do Sul": 13,
    "Minas Gerais": 14, "Pará": 15, "Paraíba": 16, "Paraná": 17, "Pernambuco": 18, "Piauí": 19,
    "Rio de Janeiro": 20, "Rio Grande do Norte": 21, "Rio Grande do Sul": 22, "Rondônia": 23,
    "Santa Catarina": 24, "Roraima": 25, "São Paulo": 26, "Sergipe": 27, "Tocantins": 28,
}  # fmt: skip
# Níveis do site (código: nome) e quando entram na busca. Tipo de cargo entra sempre.
_TIPO_DE_CARGO = {
    23: "Analista", 8: "Assistente", 9: "Atendente", 7: "Auxiliar", 16: "Consultor", 24: "Operador",
    6: "Técnico", 20: "Tecnólogo", 25: "Todos os níveis",
}  # fmt: skip
# nível do site -> níveis do perfil que o aceitam
_POR_NIVEL: dict[int, frozenset[str]] = {
    10: frozenset({"junior", "sem_experiencia"}),  # Júnior
    4: frozenset({"junior", "sem_experiencia"}),  # Trainee
    11: frozenset({"pleno"}),  # Pleno
    14: frozenset({"pleno", "senior"}),  # Especialista
    21: frozenset({"pleno", "senior"}),  # Líder
    22: frozenset({"pleno", "senior"}),  # Supervisor
    12: frozenset({"senior"}),  # Sênior
    13: frozenset({"senior"}),  # Coordenador
    15: frozenset({"senior"}),  # Gerente
    17: frozenset({"senior"}),  # Diretor
    18: frozenset({"senior"}),  # C Level
}
# nível do site -> contratos ou níveis do perfil que o aceitam
_POR_CONTRATO: dict[int, frozenset[str]] = {
    1: frozenset({"aprendiz"}),  # Jovem Aprendiz
    3: frozenset({"estagio"}),  # Estágio
    5: frozenset({"autonomo", "PJ"}),  # Freelancer
    19: frozenset({"autonomo", "PJ"}),  # Autônomo
}
_VOLUNTARIO = 2  # sem salário: nunca entra quando há filtro de nível


def niveis_do_site(niveis: frozenset[str], regimes: frozenset[str]) -> list[int]:
    """Códigos de nível para a busca, tirando os que o perfil não aceita. Vazio = sem filtro (o perfil
    não diz nível nem contrato). Sem nível no perfil, não tira nenhuma senioridade; sem contrato, não
    tira nenhum tipo de contrato."""
    if not niveis and not regimes:
        return []
    codigos = set(_TIPO_DE_CARGO)
    codigos |= {c for c, aceitos in _POR_NIVEL.items() if not niveis or aceitos & niveis}
    codigos |= {c for c, aceitos in _POR_CONTRATO.items() if not regimes or aceitos & (regimes | niveis)}
    return sorted(codigos - {_VOLUNTARIO})


def endereco(termo: str, recorte: Recorte = SEM_RECORTE, pagina: int = 1) -> str:
    """Endereço da busca com os filtros do site: modalidade, estado, cidades e nível."""
    estado = ESTADO.get(recorte.estado)
    filtros = [
        *(f"acting_mode%5D%5B%5D={_FILTRO[m]}" for m in sorted(recorte.modalidades) if m in _FILTRO),
        *([f"state%5D={estado}"] if estado else []),
        *(f"city%5D%5B%5D={quote(c)}" for c in recorte.cidades if estado),
        *(f"opportunity_level_ids%5D%5B%5D={n}" for n in niveis_do_site(recorte.niveis, recorte.regimes)),
        *(["pcd%5D=true"] if recorte.so_pcd else []),
    ]
    return (
        BUSCA.format(termo=quote(termo))
        + "".join(f"&search%5B{f}" for f in filtros)
        + (f"&page={pagina}" if pagina > 1 else "")
    )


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
    filtra_estado = True

    def buscar(
        self,
        navegador: Navegador,
        termo: str,
        recorte: Recorte = SEM_RECORTE,
        pagina: int = 1,
    ) -> list[Vaga]:
        url = endereco(termo, recorte, pagina)
        return interpretar(navegador.pegar(url), url)
