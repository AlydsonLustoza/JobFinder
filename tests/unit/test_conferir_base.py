"""Trava contra invenção no curriculo-base.md escrito pelo perfilador (jf.py conferir-base)."""

from datetime import date
from pathlib import Path

import pytest

from jobfinder.dominio.erros import EntradaInvalida
from jobfinder.dominio.origem import Achado, ResultadoOrigem, sem_secao, texto_da_conferencia_base
from jobfinder.infra.arquivos import gravar_yaml
from jobfinder.infra.repositorio_pessoas import RepositorioPessoasArquivos
from jobfinder.servicos import setup

HOJE = date(2026, 12, 16)
ORIGINAL = "Ana Lima\nAtendente na Loja Sol (2022 a 2024)\nExcel básico\n"
BASE = """# Ana Lima

## Objetivo

Atendente de SAC

## Experiência

### Atendente - Loja Sol - 2022 a 2024
- Atendimento ao cliente no balcão

## Ferramentas

- Excel básico
- SAP

## Origem dos dados

- Item X veio da Rodada Nova
"""


def test_sem_secao() -> None:
    texto = "# A\n\n## Um\nx\n## Origem dos dados\nY Z\n## Dois\ny"
    assert sem_secao(texto, "origem dos dados") == "# A\n\n## Um\nx\n## Dois\ny"


def test_texto_da_conferencia_base() -> None:
    r = ResultadoOrigem(
        [
            Achado("negado", "Inglês", "currículo base", "- Inglês"),
            Achado("so_respostas", "Word", "currículo base", "- Word", "2026-12-15, setup"),
        ]
    )
    texto = texto_da_conferencia_base(r, "2026-12-16")
    assert "- situação: **reprovado**" in texto and '- "Inglês". Linha: - Inglês' in texto
    assert '- "Word" (2026-12-15, setup)' in texto
    assert "- situação: **aprovado**" in texto_da_conferencia_base(ResultadoOrigem(), "2026-12-16")


def test_conferir_base(tmp_path: Path) -> None:
    repo = RepositorioPessoasArquivos(tmp_path)
    pessoa = repo.criar("ana-lima", "Ana Lima", HOJE)
    with pytest.raises(EntradaInvalida, match=r"Ainda não há curriculo-base\.md"):
        setup.conferir_base(repo, pessoa, HOJE)
    (pessoa.pasta / "curriculo-base.md").write_text(BASE, encoding="utf-8")
    with pytest.raises(EntradaInvalida, match="currículo original"):
        setup.conferir_base(repo, pessoa, HOJE)

    (pessoa.pasta / "entrada" / "curriculo.txt").write_text(ORIGINAL, encoding="utf-8")
    gravar_yaml(pessoa.pasta / "perfil.yml", {"nome": "Ana Lima", "cargos_desejados": ["atendente de SAC"]})
    resultado = setup.conferir_base(repo, pessoa, HOJE)
    # SAP não está no original nem nas respostas; o Objetivo pode citar os cargos desejados;
    # a seção "Origem dos dados" é controle do perfilador e não é conferida
    assert [a.item for a in resultado.do_tipo("confirmar")] == ["SAP"]
    texto = (pessoa.pasta / "entrada" / "conferencia-base.md").read_text(encoding="utf-8")
    assert "- situação: **confirmar**" in texto and '"SAP"' in texto

    # currículo original em .md: o conferencia-base.md gravado acima não conta como um segundo currículo
    (pessoa.pasta / "entrada" / "curriculo.txt").rename(pessoa.pasta / "entrada" / "curriculo.md")
    assert [p.name for p in repo.curriculos(pessoa)] == ["curriculo.md"]
    assert [a.item for a in setup.conferir_base(repo, pessoa, HOJE).do_tipo("confirmar")] == ["SAP"]
