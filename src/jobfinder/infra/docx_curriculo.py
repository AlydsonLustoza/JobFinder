"""Gera o curriculo.docx a partir dos blocos do curriculo.md, com o leiaute de dominio/curriculo_md.py."""

import io
from collections.abc import Sequence
from pathlib import Path

import docx
from docx.enum.text import WD_LINE_SPACING
from docx.shared import Cm, Pt

from jobfinder.dominio.curriculo_md import LEIAUTE, Bloco, Leiaute
from jobfinder.infra.arquivos import gravar_bytes_atomico


def gravar_curriculo_docx(
    blocos: Sequence[Bloco], destino: Path, titulo: str, leiaute: Leiaute = LEIAUTE
) -> None:
    documento = docx.Document()
    for secao in documento.sections:
        secao.page_width, secao.page_height = Cm(leiaute.largura_cm), Cm(leiaute.altura_cm)
        secao.left_margin = secao.right_margin = Cm(leiaute.margem_cm)
        secao.top_margin = secao.bottom_margin = Cm(leiaute.margem_cm)
    normal = documento.styles["Normal"]
    normal.font.name = leiaute.fonte
    normal.font.size = Pt(leiaute.paragrafo.tamanho)
    propriedades = documento.core_properties
    propriedades.author = titulo
    propriedades.title = f"Currículo - {titulo}"
    propriedades.comments = ""

    for bloco in blocos:
        estilo = leiaute.estilo(bloco.tipo)
        paragrafo = documento.add_paragraph(style="List Bullet" if bloco.tipo == "item" else None)
        formato = paragrafo.paragraph_format
        formato.space_before = Pt(estilo.antes)
        formato.space_after = Pt(estilo.depois)
        formato.line_spacing_rule = WD_LINE_SPACING.SINGLE
        if bloco.tipo == "item":
            formato.left_indent = Cm(estilo.recuo_cm)
        for trecho in bloco.trechos:
            run = paragrafo.add_run(trecho.texto)
            run.font.name = leiaute.fonte
            run.font.size = Pt(estilo.tamanho)
            run.bold = estilo.negrito or trecho.negrito

    memoria = io.BytesIO()
    documento.save(memoria)
    gravar_bytes_atomico(destino, memoria.getvalue())
