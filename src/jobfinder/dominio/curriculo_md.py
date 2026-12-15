"""Formato do curriculo.md escrito pelo redator (markdown simples) e o leiaute do DOCX gerado a partir dele.

O markdown aceito é pequeno de propósito:
- ``# Nome`` (uma vez, no começo), ``## Seção``, ``### Cargo - Empresa - período``;
- ``- item`` (lista) e linhas de texto comum;
- ``**negrito**`` dentro do texto; linhas ``---``, ``<!-- comentários -->`` e linhas vazias são ignoradas.

O currículo não tem limite de páginas (decisão do usuário em 2026-12-15).
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

TipoBloco = Literal["nome", "titulo", "subtitulo", "item", "paragrafo"]


@dataclass(frozen=True, slots=True)
class Trecho:
    texto: str
    negrito: bool = False


@dataclass(frozen=True, slots=True)
class Bloco:
    tipo: TipoBloco
    trechos: tuple[Trecho, ...]

    @property
    def texto(self) -> str:
        return "".join(t.texto for t in self.trechos)


@dataclass(frozen=True, slots=True)
class Estilo:
    tamanho: float  # pontos
    antes: float = 0  # espaço antes do parágrafo, em pontos
    depois: float = 2
    negrito: bool = False
    recuo_cm: float = 0  # recuo à esquerda (itens de lista)


@dataclass(frozen=True, slots=True)
class Leiaute:
    """Folha A4 e estilos do currículo (fonte padrão: Times New Roman, decisão do usuário em 2026-12-15)."""

    fonte: str = "Times New Roman"
    largura_cm: float = 21.0
    altura_cm: float = 29.7
    margem_cm: float = 1.5
    nome: Estilo = Estilo(16, depois=4, negrito=True)
    titulo: Estilo = Estilo(13, antes=10, depois=3, negrito=True)
    subtitulo: Estilo = Estilo(11, antes=5, depois=1, negrito=True)
    item: Estilo = Estilo(11, depois=1, recuo_cm=0.6)
    paragrafo: Estilo = Estilo(11, depois=3)

    def estilo(self, tipo: TipoBloco) -> Estilo:
        estilo: Estilo = getattr(self, tipo)
        return estilo


LEIAUTE = Leiaute()

_NEGRITO = re.compile(r"\*\*(.+?)\*\*")
_ITALICO = re.compile(r"(?<![*\w])[*_]([^*_]+)[*_](?![*\w])")


def _trechos(linha: str) -> tuple[Trecho, ...]:
    linha = _ITALICO.sub(r"\1", linha)
    trechos: list[Trecho] = []
    posicao = 0
    for achado in _NEGRITO.finditer(linha):
        if achado.start() > posicao:
            trechos.append(Trecho(linha[posicao : achado.start()]))
        trechos.append(Trecho(achado.group(1), negrito=True))
        posicao = achado.end()
    if posicao < len(linha):
        trechos.append(Trecho(linha[posicao:]))
    return tuple(t for t in trechos if t.texto)


def ler_markdown(texto: str) -> list[Bloco]:
    blocos: list[Bloco] = []
    for bruta in texto.splitlines():
        linha = bruta.strip()
        if not linha or set(linha) <= {"-", "*", "_"} or (linha.startswith("<!--") and linha.endswith("-->")):
            continue
        tipo: TipoBloco = "paragrafo"
        for prefixo, tipo_do_prefixo in (("### ", "subtitulo"), ("## ", "titulo"), ("# ", "nome")):
            if linha.startswith(prefixo):
                tipo, linha = tipo_do_prefixo, linha[len(prefixo) :]  # type: ignore[assignment]
                break
        else:
            if linha[:2] in ("- ", "* ", "• "):
                tipo, linha = "item", linha[2:]
            elif linha.startswith(">"):
                linha = linha.lstrip("> ")
        trechos = _trechos(linha.strip())
        if trechos:
            blocos.append(Bloco(tipo, trechos))
    return blocos


def texto_simples(blocos: Sequence[Bloco]) -> str:
    """Texto sem marcações, um bloco por parágrafo (para o corretor de português)."""
    return "\n\n".join(b.texto for b in blocos)
