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
_MINUSCULAS_NO_NOME = frozenset({"de", "do", "da", "dos", "das"})


def nome_do_estado(sigla: str) -> str:
    """'PE' -> 'Pernambuco'; 'RN' -> 'Rio Grande do Norte'. Sigla desconhecida: ''."""
    nome = next((n for n, s in ESTADOS.items() if s == sigla.upper()), "")
    return " ".join(p if p in _MINUSCULAS_NO_NOME else p.capitalize() for p in nome.split())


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


def sem_acento(texto: str) -> str:
    """Minúsculas e sem acentos ('Ação' -> 'acao')."""
    return unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()


def normalizar(texto: str) -> str:
    """Minúsculas, sem acentos, sem "(*)" e sem espaços repetidos (para comparar textos)."""
    return " ".join(sem_acento(texto).replace("(*)", " ").split())


def tem_frase(frase: str, texto: str) -> bool:
    """A frase aparece como palavra inteira no texto (os dois já normalizados)?"""
    return bool(frase) and re.search(rf"(?<!\w){re.escape(frase)}(?!\w)", texto) is not None


def lista_de_textos(valor: object) -> list[str]:
    """Itens de uma lista vinda de YAML/JSON como textos, sem os vazios; o que não é lista vira []."""
    return [str(v).strip() for v in valor if str(v).strip()] if isinstance(valor, list) else []


def gerar_id(nome: str) -> str:
    """'Maria José da Silva' -> 'maria-jose-da-silva'."""
    return re.sub(r"[^a-z0-9]+", "-", sem_acento(nome)).strip("-")


def formatar_reais(valor: float) -> str:
    """2500 -> 'R$ 2.500,00'."""
    return "R$ " + format(valor, ",.2f").replace(",", "X").replace(".", ",").replace("X", ".")


# Níveis de conhecimento, do menor para o maior (decisão do usuário em 2026-12-15: quem tem um nível
# atende a qualquer pedido de nível igual ou menor; ex.: "Excel intermediário" atende "Excel básico").
_NIVEIS_TEXTO = (
    "basico basica nocoes nocao iniciante elementar",
    "intermediario intermediaria medio media razoavel",
    "avancado avancada",
    "fluente especialista expert nativo",
)
NIVEIS_DE_CONHECIMENTO: dict[str, int] = {
    palavra: nivel for nivel, palavras in enumerate(_NIVEIS_TEXTO, 1) for palavra in palavras.split()
}
# Palavras que não mudam o assunto ("Conhecimento em Excel" = "Excel").
_LIGACAO_TEXTO = "conhecimento conhecimentos em de do da dos das no na com nivel"
_LIGACAO = frozenset(_LIGACAO_TEXTO.split())


def separar_nivel(nome: str) -> tuple[str, int | None]:
    """("Conhecimento em Excel intermediário") -> ("excel", 2). Sem nível escrito: None."""
    palavras = normalizar(nome.replace("-", " ").replace("/", " ")).split()
    nivel = next((NIVEIS_DE_CONHECIMENTO[p] for p in palavras if p in NIVEIS_DE_CONHECIMENTO), None)
    nucleo = " ".join(p for p in palavras if p not in NIVEIS_DE_CONHECIMENTO and p not in _LIGACAO)
    return nucleo, nivel
