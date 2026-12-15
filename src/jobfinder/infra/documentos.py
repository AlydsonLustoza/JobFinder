"""Conversão de documentos (DOCX e PDF) em texto. Só leem: quem grava o resultado é o serviço."""

import logging
from pathlib import Path

import docx
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from jobfinder.dominio.erros import EntradaInvalida

# O pypdf avisa no log sobre detalhes internos de PDFs malfeitos; não interessa à pessoa.
logging.getLogger("pypdf").setLevel(logging.ERROR)


def docx_para_texto(origem: Path) -> str:
    documento = docx.Document(str(origem))
    linhas = [p.text for p in documento.paragraphs]
    for tabela in documento.tables:
        linhas.extend(" | ".join(c.text.strip() for c in linha.cells) for linha in tabela.rows)
    return "\n".join(linhas)


def pdf_para_texto(origem: Path) -> str:
    """Texto de todas as páginas. PDF escaneado (só imagem) devolve pouco ou nenhum texto."""
    try:
        leitor = PdfReader(origem)
        if leitor.is_encrypted and not leitor.decrypt(""):
            raise EntradaInvalida(f"O PDF {origem.name} está protegido por senha. Envie uma cópia sem senha.")
        return "\n\n".join((pagina.extract_text() or "").strip() for pagina in leitor.pages)
    except (PdfReadError, ValueError, KeyError) as e:
        raise EntradaInvalida(
            f"Não consegui ler o PDF {origem.name} (arquivo danificado ou fora do padrão). "
            "Tente salvar de novo como PDF ou enviar em DOCX."
        ) from e
