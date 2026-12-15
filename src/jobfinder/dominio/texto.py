"""Funções puras de texto usadas por várias partes do sistema."""

import html
import re
import unicodedata

ESTADOS: dict[str, str] = {
    "acre": "AC", "alagoas": "AL", "amapá": "AP", "amazonas": "AM", "bahia": "BA", "ceará": "CE",
    "distrito federal": "DF", "espírito santo": "ES", "goiás": "GO", "maranhão": "MA", "mato grosso": "MT",
    "mato grosso do sul": "MS", "minas gerais": "MG", "pará": "PA", "paraíba": "PB", "paraná": "PR",
    "pernambuco": "PE", "piauí": "PI", "rio de janeiro": "RJ", "rio grande do norte": "RN",
    "rio grande do sul": "RS", "rondônia": "RO", "roraima": "RR", "santa catarina": "SC",
    "são paulo": "SP", "sergipe": "SE", "tocantins": "TO",
}  # fmt: skip

_TAG = re.compile(r"<[^>]+>")


def limpar(texto: str | None) -> str:
    """Tira espaços repetidos e quebras de linha."""
    return " ".join((texto or "").split())


def texto_de_html(trecho: str | None) -> str:
    """Converte um pedaço de HTML em texto simples."""
    return limpar(html.unescape(_TAG.sub(" ", trecho or "")))


def uf(estado: str | None) -> str:
    """Converte o nome do estado na sigla ('São Paulo' -> 'SP'). Sigla ou texto desconhecido ficam iguais."""
    estado = limpar(estado)
    if len(estado) == 2:
        return estado.upper()
    return ESTADOS.get(estado.lower(), estado)


def normalizar(texto: str) -> str:
    """Minúsculas, sem acentos, sem "(*)" e sem espaços repetidos (para comparar textos)."""
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return " ".join(sem_acento.replace("(*)", " ").lower().split())


def gerar_id(nome: str) -> str:
    """'Maria José da Silva' -> 'maria-jose-da-silva'."""
    ascii_ = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", ascii_.lower()).strip("-")


def formatar_reais(valor: float) -> str:
    """2500 -> 'R$ 2.500,00'."""
    return "R$ " + format(valor, ",.2f").replace(",", "X").replace(".", ",").replace("X", ".")
