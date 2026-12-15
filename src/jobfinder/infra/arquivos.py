"""Leitura e gravação segura de YAML e JSON (sempre yaml.safe_load; gravação atômica)."""

import json
import os
import tempfile
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import yaml


def ler_yaml(caminho: Path) -> dict[str, Any] | None:
    """None se o arquivo não existir. Erro se o conteúdo não for um mapa."""
    if not caminho.exists():
        return None
    with caminho.open(encoding="utf-8") as f:
        dados = yaml.safe_load(f)
    if dados is None:
        return {}
    if not isinstance(dados, dict):
        raise ValueError(f"{caminho.name} precisa ser um mapa (chave: valor).")
    return dados


def gravar_texto_atomico(caminho: Path, texto: str, *, encoding: str = "utf-8") -> None:
    """Grava num arquivo temporário e depois troca, para nunca deixar o arquivo pela metade.
    Levanta PermissionError se o destino estiver aberto em outro programa (Windows)."""
    caminho.parent.mkdir(parents=True, exist_ok=True)
    fd, temporario = tempfile.mkstemp(dir=caminho.parent, prefix=f".{caminho.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding=encoding, newline="") as f:
            f.write(texto)
        Path(temporario).replace(caminho)
    except BaseException:
        Path(temporario).unlink(missing_ok=True)
        raise


def gravar_bytes_atomico(caminho: Path, conteudo: bytes) -> None:
    """Como gravar_texto_atomico, para arquivos binários (ex.: DOCX)."""
    caminho.parent.mkdir(parents=True, exist_ok=True)
    fd, temporario = tempfile.mkstemp(dir=caminho.parent, prefix=f".{caminho.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(conteudo)
        Path(temporario).replace(caminho)
    except BaseException:
        Path(temporario).unlink(missing_ok=True)
        raise


def gravar_yaml(caminho: Path, dados: Mapping[str, Any]) -> None:
    gravar_texto_atomico(caminho, yaml.safe_dump(dict(dados), allow_unicode=True, sort_keys=False))


def ler_json(caminho: Path) -> Any:  # noqa: ANN401 - JSON pode ter qualquer formato; quem chama confere
    if not caminho.exists():
        return None
    with caminho.open(encoding="utf-8") as f:
        return json.load(f)


def gravar_json(caminho: Path, dados: Any) -> None:  # noqa: ANN401
    gravar_texto_atomico(caminho, json.dumps(dados, ensure_ascii=False, indent=2))
