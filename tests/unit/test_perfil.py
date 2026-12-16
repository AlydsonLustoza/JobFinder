from typing import Any

import pytest

from jobfinder.dominio.perfil import (
    cargos_desejados,
    linhas_do_resumo,
    modalidades_da_busca,
    validar_perfil,
)

PERFIL_OK: dict[str, Any] = {
    "nome": "Ana Lima",
    "localizacao": {"cidade": "Recife", "estado": "PE"},
    "escolaridade": {"nivel": "medio"},
    "idiomas": [{"idioma": "Inglês", "nivel": "basico"}],
    "cargos_desejados": ["Atendente", "Auxiliar administrativo"],
    "preferencias": {"regimes_aceitos": ["CLT"], "modalidades_aceitas": ["remoto"], "niveis": ["junior"]},
    "salario_minimo": 2000,
    "equipamento": {"computador": True},
}


def test_perfil_completo_passa() -> None:
    v = validar_perfil(PERFIL_OK)
    assert v.ok
    assert v.erros == []
    assert v.avisos == []


def test_valores_desconhecidos_dao_erro() -> None:
    perfil = PERFIL_OK | {
        "escolaridade": {"nivel": "doutorado"},
        "preferencias": {
            "regimes_aceitos": ["CLT", "bico"],
            "modalidades_aceitas": ["lua"],
            "niveis": ["mestre"],
        },
        "salario_minimo": "dois mil",
        "idiomas": [{"idioma": "Inglês", "nivel": "nativo"}],
    }
    erros = " | ".join(validar_perfil(perfil).erros)
    for trecho in ("escolaridade.nivel", "bico", "lua", "mestre", "salario_minimo", "Idioma"):
        assert trecho in erros


def test_campos_faltando() -> None:
    v = validar_perfil({})
    assert not v.ok
    assert any("nome" in e for e in v.erros)
    assert any("Salário" in a for a in v.avisos)
    assert any("cargo" in a for a in v.avisos)


def test_lista_com_tipo_errado() -> None:
    v = validar_perfil(PERFIL_OK | {"cargos_descartados": "vendas"})
    assert any("cargos_descartados" in e for e in v.erros)


def test_avisos_de_cidade_e_computador() -> None:
    perfil = PERFIL_OK | {
        "preferencias": {"regimes_aceitos": ["CLT"], "modalidades_aceitas": ["remoto", "hibrido"]},
        "equipamento": {},
    }
    avisos = " | ".join(validar_perfil(perfil).avisos)
    assert "cidades" in avisos
    assert "computador" in avisos


def test_salario_booleano_nao_vale() -> None:
    assert not validar_perfil(PERFIL_OK | {"salario_minimo": True}).ok


def test_cargos_desejados() -> None:
    assert cargos_desejados({"cargos_desejados": [" Atendente ", "", 3]}) == ["Atendente", "3"]
    assert cargos_desejados({"cargos_desejados": "Atendente"}) == []


def test_resumo_em_linguagem_simples() -> None:
    texto = "\n".join(linhas_do_resumo(PERFIL_OK | {"pendencias": ["telefone"]}))
    assert "Pessoa: Ana Lima" in texto
    assert "ensino médio completo" in texto
    assert "CLT (carteira assinada)" in texto
    assert "R$ 2.000,00" in texto
    assert "Inglês (básico)" in texto
    assert "Pendências: telefone" in texto


def test_resumo_de_perfil_vazio() -> None:
    texto = "\n".join(linhas_do_resumo({"preferencias": {"cidades_aceitas": ["Recife"]}}))
    assert "Salário mínimo: (não informado)" in texto
    assert "Idiomas além do português: nenhum" in texto
    assert "Cidades para híbrido/presencial: Recife" in texto


@pytest.mark.parametrize(
    ("aceitas", "esperado"),
    [
        (["remoto"], {"remoto"}),
        (["remoto", "hibrido"], {"remoto", "hibrido"}),
        (["presencial", "hibrido", "remoto"], set()),  # aceita todas: sem filtro
        ([], set()),
        (["remoto", "outra"], {"remoto"}),
        ("remoto", set()),  # formato errado: sem filtro
    ],
)
def test_modalidades_da_busca(aceitas: object, esperado: set[str]) -> None:
    assert modalidades_da_busca({"preferencias": {"modalidades_aceitas": aceitas}}) == esperado
    assert modalidades_da_busca({}) == frozenset()
