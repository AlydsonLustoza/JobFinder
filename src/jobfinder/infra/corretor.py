"""Correção de português com o LanguageTool rodando no próprio computador (pt-BR).

Nunca usa o serviço online do LanguageTool, que mandaria o currículo para fora. Também não baixa
nada durante a conferência: se o LanguageTool não estiver instalado, avisa como instalar.
"""

import logging
import os
import shutil
from pathlib import Path
from types import TracebackType
from typing import Self

import language_tool_python
from language_tool_python.download_lt import LTP_DOWNLOAD_VERSION
from language_tool_python.exceptions import LanguageToolError
from language_tool_python.utils import get_language_tool_download_path

from jobfinder.dominio.conferencia import ProblemaPortugues
from jobfinder.dominio.erros import CorretorIndisponivel

IDIOMA = "pt-BR"
MAXIMO_DE_SUGESTOES = 3
log = logging.getLogger(__name__)
logging.getLogger("language_tool_python").setLevel(logging.ERROR)


def _garantir_java() -> None:
    """O LanguageTool procura o Java no PATH. Se não estiver lá, tenta o JAVA_HOME (instalação do
    Temurin). Só altera o PATH deste processo."""
    if shutil.which("java"):
        return
    java_home = os.environ.get("JAVA_HOME", "")
    pasta = Path(java_home) / "bin" if java_home else None
    if pasta is None or not (shutil.which("java", path=str(pasta))):
        raise CorretorIndisponivel(
            "não achei o Java (necessário para o LanguageTool). Instale o Java 17 ou mais novo "
            "(ex.: Eclipse Temurin) e abra o terminal de novo."
        )
    os.environ["PATH"] = f"{pasta}{os.pathsep}{os.environ.get('PATH', '')}"


def _garantir_instalado() -> None:
    pasta = get_language_tool_download_path() / f"LanguageTool-{LTP_DOWNLOAD_VERSION}"
    if not pasta.is_dir():
        raise CorretorIndisponivel(
            f"o LanguageTool {LTP_DOWNLOAD_VERSION} não está instalado neste computador. Para instalar "
            "(uma vez só, baixa do site oficial): python -m uv run python -c "
            "\"import language_tool_python as l; l.LanguageTool('pt-BR').close()\""
        )


class CorretorLanguageTool:
    """Abre o LanguageTool local na primeira conferência e fecha no fim (use com ``with``)."""

    def __init__(self) -> None:
        self._ferramenta: language_tool_python.LanguageTool | None = None

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self, tipo: type[BaseException] | None, erro: BaseException | None, rastro: TracebackType | None
    ) -> None:
        self.fechar()

    def fechar(self) -> None:
        if self._ferramenta is not None:
            self._ferramenta.close()
            self._ferramenta = None

    def _abrir(self) -> language_tool_python.LanguageTool:
        if self._ferramenta is None:
            _garantir_java()
            _garantir_instalado()
            try:
                ferramenta = language_tool_python.LanguageTool(IDIOMA)
            except (LanguageToolError, OSError) as e:
                raise CorretorIndisponivel(f"o LanguageTool não abriu: {e}") from e
            if ferramenta.is_remote:  # defesa: nunca mandar o texto para fora
                ferramenta.close()
                raise CorretorIndisponivel("o LanguageTool tentou usar um servidor de fora; recusei.")
            self._ferramenta = ferramenta
        return self._ferramenta

    def verificar(self, texto: str) -> list[ProblemaPortugues]:
        ferramenta = self._abrir()
        try:
            achados = ferramenta.check(texto)
        except LanguageToolError as e:
            raise CorretorIndisponivel(f"o LanguageTool falhou: {e}") from e
        return [
            ProblemaPortugues(
                regra=m.rule_id,
                categoria=m.category,
                mensagem=m.message,
                trecho=texto[m.offset : m.offset + m.error_length],
                sugestoes=tuple(m.replacements[:MAXIMO_DE_SUGESTOES]),
            )
            for m in achados
        ]
