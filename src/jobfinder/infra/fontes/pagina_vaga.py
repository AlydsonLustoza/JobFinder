"""Leitura da página de UMA vaga, de qualquer site (link colado pela pessoa, ou vaga da 99jobs).

Usa os dados estruturados que os sites publicam para o Google (padrão schema.org JobPosting, em
<script type="application/ld+json">). Sem esses dados, guarda o título e o texto da página, e a
vaga fica para a pessoa conferir.
"""

import html
import json
import re
from collections.abc import Iterator, Mapping
from typing import Any

from jobfinder.dominio.texto import formatar_reais, limpar, normalizar, texto_de_html, uf
from jobfinder.dominio.vaga import PaginaDeVaga

_LD_JSON = re.compile(r"<script[^>]*application/ld\+json[^>]*>(.*?)</script\s*>", re.S | re.I)
_TITULO = re.compile(r"<title[^>]*>(.*?)</title\s*>", re.S | re.I)
_OG_TITULO = re.compile(r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']*)', re.I)
_SEM_CONTEUDO = re.compile(r"<(script|style|noscript|head)\b.*?</\1\s*>", re.S | re.I)
MAXIMO_DE_TEXTO = 15000
# Título da página sem dados organizados: "Cargo na empresa Empresa | 99jobs.com"
_NOME_DO_SITE = re.compile(r"\s*[|–-]\s*[\w-]+(?:\.[\w-]+)+\s*$")
_NA_EMPRESA = re.compile(r"^(.+?)\s+na empresa\s+(.+)$", re.I)

# employmentType do schema.org: só o que tem tradução certa (FULL_TIME pode ser CLT ou PJ).
CONTRATO_SCHEMA = {"INTERN": "estagio", "TEMPORARY": "temporario"}
CONTRATO_TEXTO = {
    "clt": "CLT", "efetivo": "CLT", "pj": "PJ", "pessoa juridica": "PJ", "estagio": "estagio",
    "temporario": "temporario", "aprendiz": "aprendiz", "jovem aprendiz": "aprendiz",
    "autonomo": "autonomo", "freelancer": "autonomo",
}  # fmt: skip


def _objetos(dado: object) -> Iterator[Mapping[str, Any]]:
    if isinstance(dado, list):
        for item in dado:
            yield from _objetos(item)
    elif isinstance(dado, Mapping):
        yield dado
        yield from _objetos(dado.get("@graph"))


def _eh_vaga(objeto: Mapping[str, Any]) -> bool:
    tipo = objeto.get("@type")
    return "JobPosting" in (tipo if isinstance(tipo, list) else [tipo])


def _texto(valor: object) -> str:
    if isinstance(valor, Mapping):
        return _texto(valor.get("name") or valor.get("value"))
    return limpar(str(valor)) if isinstance(valor, str | int | float) and not isinstance(valor, bool) else ""


def _primeiro(valor: object) -> Mapping[str, Any]:
    if isinstance(valor, list):
        valor = valor[0] if valor else {}
    return valor if isinstance(valor, Mapping) else {}


def _contrato(valor: object) -> str:
    for item in valor if isinstance(valor, list) else [valor]:
        texto = _texto(item)
        if texto.upper() in CONTRATO_SCHEMA:
            return CONTRATO_SCHEMA[texto.upper()]
        if achado := CONTRATO_TEXTO.get(normalizar(texto)):
            return achado
    return ""


def _salario(valor: object) -> str:
    quantia = _primeiro(_primeiro(valor).get("value")) or _primeiro(valor)
    if _texto(quantia.get("unitText")).upper() not in {"", "MONTH"}:
        return ""  # por hora ou por ano: não dá para comparar com o salário mensal
    numeros = []
    for chave in ("value", "maxValue", "minValue"):
        try:
            numeros.append(float(str(quantia.get(chave))))
        except ValueError:
            continue
    return formatar_reais(max(numeros)) if numeros else ""


def _da_vaga(objeto: Mapping[str, Any]) -> PaginaDeVaga:
    endereco = _primeiro(_primeiro(objeto.get("jobLocation")).get("address"))
    remoto = "TELECOMMUTE" in _texto(objeto.get("jobLocationType")).upper()
    descricao = texto_de_html(html.unescape(_texto(objeto.get("description")) or ""))
    return PaginaDeVaga(
        estruturado=True,
        titulo=_texto(objeto.get("title")),
        empresa=_texto(objeto.get("hiringOrganization")),
        cidade=_texto(endereco.get("addressLocality")),
        estado=uf(_texto(endereco.get("addressRegion"))),
        modalidade="remoto" if remoto else "",
        contrato=_contrato(objeto.get("employmentType")),
        publicada_em=_texto(objeto.get("datePosted"))[:10],
        prazo=_texto(objeto.get("validThrough"))[:10],
        salario=_salario(objeto.get("baseSalary")),
        descricao=descricao[:MAXIMO_DE_TEXTO],
    )


def _json(bloco: str) -> object:
    """Lê o bloco de dados; alguns sites o publicam com as aspas escapadas (&quot;) ou com quebras de
    linha dentro dos textos (99jobs, 2026-12-17), o que o JSON estrito recusa."""
    for texto in (bloco, html.unescape(bloco)):
        try:
            return json.loads(texto, strict=False)
        except json.JSONDecodeError:
            continue
    return None


def interpretar(pagina: str) -> PaginaDeVaga:
    """Lê a página de uma vaga. Função pura (sem rede)."""
    for bloco in _LD_JSON.findall(pagina):
        dado = _json(bloco)
        vaga = next((o for o in _objetos(dado) if _eh_vaga(o)), None)
        if vaga is not None:
            return _da_vaga(vaga)
    achado = _OG_TITULO.search(pagina) or _TITULO.search(pagina)
    corpo = texto_de_html(_SEM_CONTEUDO.sub(" ", pagina))
    titulo = _NOME_DO_SITE.sub("", texto_de_html(achado.group(1))) if achado else ""
    empresa = ""
    if partes := _NA_EMPRESA.match(titulo):
        titulo, empresa = partes.group(1).strip(), partes.group(2).strip()
    return PaginaDeVaga(estruturado=False, titulo=titulo, empresa=empresa, descricao=corpo[:MAXIMO_DE_TEXTO])
