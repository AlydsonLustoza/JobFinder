"""Conversão de documentos em texto."""

from pathlib import Path

import docx

from jobfinder.infra.arquivos import gravar_texto_atomico


def docx_para_texto(origem: Path, destino: Path) -> None:
    documento = docx.Document(str(origem))
    linhas = [p.text for p in documento.paragraphs]
    for tabela in documento.tables:
        linhas.extend(" | ".join(c.text.strip() for c in linha.cells) for linha in tabela.rows)
    gravar_texto_atomico(destino, "\n".join(linhas))
