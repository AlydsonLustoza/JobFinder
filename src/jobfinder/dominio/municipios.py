"""Municípios do Brasil (lista do IBGE) e o local escrito no título das vagas.

Muitas vagas trazem o local só no título, em formatos variados: "Atendente - Marabá",
"(Guarulhos)", "filial presidente prudente", "ame itapevi". Para não confundir palavras comuns
com cidades, o município só é procurado no fim de cada trecho do título (os trechos são
separados por "-", "|", "(", "/", "," ou " I "), que é onde as empresas escrevem o local.
"""

import csv
import re
from collections.abc import Mapping

from jobfinder.dominio.texto import ESTADOS, normalizar

Municipios = Mapping[str, frozenset[str]]  # nome normalizado -> UFs com esse nome
SEM_MUNICIPIOS: Municipios = {}

SIGLAS = frozenset(ESTADOS.values())
MAXIMO_DE_PALAVRAS = 6
MINIMO_DE_LETRAS_NO_COMECO = 8  # "presidente prude" (título cortado) -> Presidente Prudente
# Palavras depois das quais vem o local, nos títulos sem separador ("... filial nova jerusalem").
MARCADORES_DE_LOCAL = frozenset({"filial", "unidade", "agencia", "ag", "loja", "shopping", "hospital", "ame"})
_SEPARADORES = re.compile(r"\s*(?:[|()\[\]/,;:–]|\s-\s|-\s|\s-|\si\s)\s*")
_FINAL_DESCARTAVEL = re.compile(r"^(?:\d+|[ivx]+|n[ºo]?\s*\d+)$")
_BARRA_UF = re.compile(rf"\s*/\s*({'|'.join(sorted(s.lower() for s in SIGLAS))})(?![a-z])")
# Antes de um nome de bairro ("Vila Leopoldina", "Jardim Florestal"): o nome não é a cidade.
PALAVRAS_DE_BAIRRO = frozenset({
    "vila", "vl", "jardim", "jd", "parque", "pq", "setor", "praca", "bairro", "conjunto", "residencial",
    "recanto", "chacara", "nucleo", "largo", "avenida", "av", "rua", "estrada", "rodovia", "alto", "morro",
})  # fmt: skip


_NOME_DO_ESTADO = {sigla: nome for nome, sigla in ESTADOS.items()}


def ordem_da_lista(nome: str, uf: str) -> tuple[str, str, str]:
    """Ordem do arquivo de municípios: estados pelo nome por extenso (Acre, Alagoas, Amapá...) e,
    dentro de cada estado, cidades em ordem alfabética, sem contar acentos nem maiúsculas."""
    return normalizar(_NOME_DO_ESTADO.get(uf, uf)), normalizar(nome), nome


def ler_municipios(texto_csv: str) -> dict[str, frozenset[str]]:
    """Lê o CSV "nome;uf;..." (linhas que começam com # são comentário)."""
    linhas = (linha for linha in texto_csv.splitlines() if linha.strip() and not linha.startswith("#"))
    por_nome: dict[str, set[str]] = {}
    for registro in csv.DictReader(linhas, delimiter=";"):
        nome, uf = normalizar(registro.get("nome") or ""), (registro.get("uf") or "").strip().upper()
        if nome and uf in SIGLAS:
            por_nome.setdefault(nome, set()).add(uf)
    return {nome: frozenset(ufs) for nome, ufs in por_nome.items()}


def _trechos(titulo: str) -> list[list[str]]:
    """Trechos do título, cada um como lista de palavras normalizadas."""
    texto = _BARRA_UF.sub(r" \1", f" {normalizar(titulo)} ")  # "Barra Funda/SP" -> "barra funda sp"
    trechos: list[list[str]] = []
    for pedaco in (t.split() for t in _SEPARADORES.split(texto) if t.strip()):
        if trechos and len(pedaco) == 1 and pedaco[0].upper() in SIGLAS:
            trechos[-1] = [*trechos[-1], pedaco[0]]  # "Recife - PE": a sigla fica com a cidade
        else:
            trechos.append(pedaco)
    # Nos títulos sem separador, o que vem depois de "filial", "unidade"... também é um trecho.
    for palavras in list(trechos):
        marcas = [i for i, p in enumerate(palavras) if p.strip(".") in MARCADORES_DE_LOCAL]
        if marcas and marcas[-1] + 1 < len(palavras):
            trechos.append(palavras[marcas[-1] + 1 :])
    return trechos


def _limpar_final(palavras: list[str]) -> tuple[list[str], str]:
    """Tira do fim números, algarismos romanos e a sigla do estado. Devolve (palavras, UF achada)."""
    uf = ""
    while palavras:
        ultima = palavras[-1].strip(".")
        if ultima.upper() in SIGLAS and not uf and len(palavras) > 1:
            uf, palavras = ultima.upper(), palavras[:-1]
        elif _FINAL_DESCARTAVEL.match(ultima):
            palavras = palavras[:-1]
        else:
            break
    return palavras, uf


def _no_fim(palavras: list[str], municipios: Municipios) -> str:
    """Maior nome de município que termina o trecho ("... ferraz de vasconcelos")."""
    for tamanho in range(min(MAXIMO_DE_PALAVRAS, len(palavras)), 0, -1):
        nome = " ".join(palavras[-tamanho:])
        if nome in municipios:
            antes = palavras[-tamanho - 1] if tamanho < len(palavras) else ""
            return "" if antes.strip(".") in PALAVRAS_DE_BAIRRO else nome
    return ""


def _comeco_unico(palavras: list[str], municipios: Municipios) -> str:
    """Título cortado: o trecho todo é o começo de um único município ("presidente prude")."""
    inicio = " ".join(palavras)
    if len(inicio) < MINIMO_DE_LETRAS_NO_COMECO or " " not in inicio:
        return ""
    achados = [nome for nome in municipios if nome.startswith(inicio)]
    return achados[0] if len(achados) == 1 else ""


def municipios_no_titulo(titulo: str, municipios: Municipios) -> list[tuple[str, str]]:
    """Municípios escritos no título: [(nome normalizado, UF)]. A UF fica "" quando o nome existe
    em mais de um estado e o título não diz qual."""
    achados: list[tuple[str, str]] = []
    if not municipios:
        return achados
    for trecho in _trechos(titulo):
        palavras, uf = _limpar_final(trecho)
        nome = _no_fim(palavras, municipios) or _comeco_unico(palavras, municipios)
        if not nome:
            continue
        ufs = municipios[nome]
        if uf and uf not in ufs:
            continue  # "Recife - SP" não existe: não é a cidade
        sigla = uf or (next(iter(ufs)) if len(ufs) == 1 else "")
        if (nome, sigla) not in achados:
            achados.append((nome, sigla))
    return achados


def local_no_titulo(titulo: str) -> str:
    """O trecho do título que parece indicar o local (ex.: "filial jardim florestal"), para o aviso."""
    texto = " ".join(titulo.split())
    m = re.search(r"\b(?:filial|unidade|ag[eê]ncia|ag\.|loja|shopping|hospital)\b.*$", texto, re.IGNORECASE)
    return m.group(0).strip() if m else ""
