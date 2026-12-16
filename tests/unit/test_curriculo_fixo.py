"""Partes fixas do currículo (cabeçalho, Formação, Idiomas) montadas pelo script."""

from typing import Any

import pytest

from jobfinder.dominio.curriculo_fixo import (
    Secao,
    montar_curriculo,
    partes_fixas,
    separar_secoes,
    titulos_trocados,
)
from jobfinder.dominio.erros import EntradaInvalida

PERFIL: dict[str, Any] = {
    "nome": "Ana Lima",
    "contato": {"email": "ana@x.com", "telefone": "(11) 99999-0000", "linkedin": ""},
    "localizacao": {"cidade": "São Paulo", "estado": "SP"},
    "escolaridade": {"curso": "Administração", "instituicao": "Faculdade X", "conclusao": "2027"},
    "idiomas": [{"idioma": "Inglês", "nivel": "intermediario"}],
}
BASE = """# Ana Lima

Pessoa fictícia de teste: todos os dados são inventados.

## Experiência

### Atendente - Loja Sol - 2022 a 2024
- Atendimento ao cliente

## Formação acadêmica

- **Administração** - Faculdade X - cursando, previsão 2027
- **Técnico em Logística** - Escola Y - 2020

## Idiomas

- Inglês - intermediário
- Espanhol - básico

## Origem dos dados

- controle
"""
CORPO = """# Ana Lima

São Paulo | ana@x.com

## Ferramentas e habilidades

- Excel intermediário

## Objetivo

Atendente de SAC na Empresa Boa

## Formação

- **Curso inventado** - Lugar - 2020

## Experiência

### Atendente - Loja Sol - 2022 a 2024
- Atendimento ao cliente por telefone

## Resumo

Atendimento ao cliente há dois anos.

## Disponibilidade

Qualquer horário.
"""


def test_separar_secoes() -> None:
    comeco, secoes = separar_secoes("# A\n\nx\n## Um\n- a\n## Dois\n")
    assert comeco == ["# A", "", "x"] and secoes == [Secao("Um", ("- a",)), Secao("Dois", ())]


def test_partes_fixas_vem_do_curriculo_base() -> None:
    fixas = partes_fixas(BASE, PERFIL)
    assert fixas.cabecalho == (
        "# Ana Lima",
        "",
        "São Paulo - SP | ana@x.com | (11) 99999-0000",
        "",
        "Pessoa fictícia de teste: todos os dados são inventados.",
    )
    assert fixas.formacao is not None and "Técnico em Logística" in "\n".join(fixas.formacao.linhas)
    assert fixas.idiomas is not None and "- Espanhol - básico" in fixas.idiomas.linhas


def test_sem_secoes_na_base_usa_o_perfil() -> None:
    fixas = partes_fixas("# Ana Lima\n\n## Experiência\n- x\n", PERFIL)
    assert fixas.cabecalho == ("# Ana Lima", "", "São Paulo - SP | ana@x.com | (11) 99999-0000")
    assert fixas.formacao == Secao("Formação", ("", "- **Administração** - Faculdade X - 2027"))
    assert fixas.idiomas == Secao("Idiomas", ("", "- Inglês - intermediário"))
    vazio = partes_fixas("", {"nome": "Ana", "contato": PERFIL["contato"]})
    assert (vazio.formacao, vazio.idiomas) == (None, None)


@pytest.mark.parametrize(
    ("contato", "falta"),
    [
        ({}, "e-mail e telefone"),
        ({"email": "ana@x.com"}, "telefone"),
        ({"telefone": "1", "email": " "}, "e-mail"),
    ],
)
def test_contato_obrigatorio(contato: dict[str, str], falta: str) -> None:
    with pytest.raises(EntradaInvalida, match=f"falta {falta} no perfil"):
        partes_fixas(BASE, {**PERFIL, "contato": contato})


def test_montar_curriculo() -> None:
    texto = montar_curriculo(CORPO, partes_fixas(BASE, PERFIL))
    titulos = [linha for linha in texto.splitlines() if linha.startswith("#")]
    assert titulos == [
        "# Ana Lima",
        "## Objetivo",
        "## Resumo",
        "## Experiência",
        "### Atendente - Loja Sol - 2022 a 2024",
        "## Formação acadêmica",
        "## Idiomas",
        "## Disponibilidade",
        "## Ferramentas e habilidades",
    ]
    # o que o redator pôs em nome, contato e Formação é trocado pelo fixo
    assert "Curso inventado" not in texto and "São Paulo | ana@x.com\n" not in texto
    assert "Técnico em Logística" in texto and texto.endswith("- Excel intermediário\n")
    assert "Origem dos dados" not in texto


def test_montar_sem_formacao_nem_idiomas() -> None:
    fixas = partes_fixas("", {"nome": "Ana", "contato": {"email": "a@x.com", "telefone": "1"}})
    texto = montar_curriculo("## Resumo\n\n\nTexto.\n\n## Cursos\n\n", fixas)
    assert texto == "# Ana\n\na@x.com | 1\n\n## Resumo\n\nTexto.\n"


BASE_EXPERIENCIA = """# Ana

## Experiência

### Auxiliar Administrativo - Loja Boa - mar/2020 a jan/2022
- arquivo

### Atendente - Mercado Sol - 2018 a 2019
"""


def test_titulos_trocados() -> None:
    corpo = """## Experiência

### Auxiliar Administrativo - Loja Boa - 2020 a 2022
- arquivo

### Mercado Sol - Atendente - 2018 a 2019

### Estágio - Escola - sem data
"""
    assert titulos_trocados(corpo, BASE_EXPERIENCIA) == []  # período e ordem mudam sem problema
    trocado = corpo.replace("### Auxiliar Administrativo", "### Analista Administrativo")
    assert titulos_trocados(trocado, BASE_EXPERIENCIA) == [
        (
            "Analista Administrativo - Loja Boa - 2020 a 2022",
            "Auxiliar Administrativo - Loja Boa - mar/2020 a jan/2022",
        )
    ]
    assert titulos_trocados(corpo.replace("Mercado Sol", "Mercado Lua"), BASE_EXPERIENCIA) != []
    assert titulos_trocados(trocado, "# Ana\n") == []  # base sem títulos: nada a comparar
