"""DOCX de verdade e o corretor de português local.

O teste do LanguageTool só roda se o Java e o LanguageTool estiverem instalados."""

import os
import shutil
from pathlib import Path

import docx
import pytest

from jobfinder.dominio.curriculo_md import ler_markdown
from jobfinder.dominio.erros import CorretorIndisponivel
from jobfinder.infra import corretor as modulo_corretor
from jobfinder.infra.corretor import CorretorLanguageTool
from jobfinder.infra.docx_curriculo import gravar_curriculo_docx


def test_docx_do_curriculo(tmp_path: Path) -> None:
    blocos = ler_markdown(
        "# Ana Lima\n\nSão Paulo\n\n## Experiência\n\n### Aprendiz - Banco\n- Uso de **Excel**\n"
    )
    destino = tmp_path / "c" / "curriculo.docx"
    gravar_curriculo_docx(blocos, destino, "Ana Lima")
    lido = docx.Document(str(destino))
    textos = [p.text for p in lido.paragraphs]
    assert textos == ["Ana Lima", "São Paulo", "Experiência", "Aprendiz - Banco", "Uso de Excel"]
    estilo = lido.paragraphs[-1].style
    assert estilo is not None and estilo.name == "List Bullet"
    assert lido.paragraphs[-1].runs[1].bold and lido.paragraphs[0].runs[0].bold
    assert lido.core_properties.author == "Ana Lima"
    assert {r.font.name for p in lido.paragraphs for r in p.runs} == {"Times New Roman"}
    assert lido.styles["Normal"].font.name == "Times New Roman"
    assert list(destino.parent.glob("*.tmp")) == []


def test_sem_java_o_corretor_avisa(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(shutil, "which", lambda *_a, **_k: None)
    monkeypatch.delenv("JAVA_HOME", raising=False)
    with pytest.raises(CorretorIndisponivel, match="não achei o Java"):
        modulo_corretor._garantir_java()
    monkeypatch.setenv("JAVA_HOME", str(tmp_path))
    with pytest.raises(CorretorIndisponivel, match="não achei o Java"):
        modulo_corretor._garantir_java()


def test_java_pelo_java_home(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    def which(nome: str, path: str | None = None) -> str | None:
        return str(Path(path) / nome) if path else None

    monkeypatch.setattr(shutil, "which", which)
    monkeypatch.setenv("JAVA_HOME", str(tmp_path))
    monkeypatch.setenv("PATH", "")
    modulo_corretor._garantir_java()
    assert str(tmp_path / "bin") in os.environ["PATH"]


def test_languagetool_nao_instalado(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(modulo_corretor, "get_language_tool_download_path", lambda: tmp_path)
    with pytest.raises(CorretorIndisponivel, match="não está instalado"):
        modulo_corretor._garantir_instalado()


def _languagetool_disponivel() -> bool:
    try:
        modulo_corretor._garantir_java()
        modulo_corretor._garantir_instalado()
    except CorretorIndisponivel:
        return False
    return True


@pytest.mark.skipif(not _languagetool_disponivel(), reason="Java ou LanguageTool não instalados")
def test_languagetool_local_acha_erro_de_concordancia() -> None:
    with CorretorLanguageTool() as corretor:
        problemas = corretor.verificar("Eles fazem muitas coisa no escritório.")
        assert any(p.trecho == "muitas coisa" for p in problemas)
        assert corretor.verificar("Eu trabalho no escritório.") == []
    assert corretor._ferramenta is None
