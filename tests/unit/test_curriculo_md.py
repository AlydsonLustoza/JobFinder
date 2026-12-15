"""Formato do curriculo.md e o leiaute do DOCX."""

from jobfinder.dominio.curriculo_md import LEIAUTE, Trecho, ler_markdown, texto_simples

CURRICULO = """# Ana Lima

São Paulo - SP | ana@exemplo.invalid

<!-- comentário do redator -->
---
> Aviso: pessoa fictícia.

## Experiência

### Jovem aprendiz - Banco Modelo - 2023
- Atendimento com **Excel** e *Word*
* Arquivo de documentos
"""


def test_le_os_elementos_aceitos() -> None:
    blocos = ler_markdown(CURRICULO)
    assert [b.tipo for b in blocos] == [
        "nome",
        "paragrafo",
        "paragrafo",
        "titulo",
        "subtitulo",
        "item",
        "item",
    ]
    assert blocos[2].texto == "Aviso: pessoa fictícia."
    assert blocos[5].trechos == (Trecho("Atendimento com "), Trecho("Excel", negrito=True), Trecho(" e Word"))
    assert texto_simples(blocos).startswith("Ana Lima\n\nSão Paulo")


def test_leiaute_padrao() -> None:
    assert LEIAUTE.fonte == "Times New Roman"
    assert LEIAUTE.estilo("item").recuo_cm > 0
    assert ler_markdown("\n\n**\n") == []
