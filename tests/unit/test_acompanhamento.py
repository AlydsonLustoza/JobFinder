"""Fase 5 por script: envio, resposta da empresa, pendentes, acompanhamento.md e follow-up."""

from datetime import date
from pathlib import Path

import pytest

from jobfinder.dominio.acompanhamento import (
    Acompanhamento,
    Candidatura,
    data_valida,
    ler_acompanhamento,
    pendentes,
    texto_do_acompanhamento,
    texto_do_followup,
)
from jobfinder.dominio.erros import EntradaInvalida
from jobfinder.dominio.pessoa import Pessoa
from jobfinder.infra.repositorio_pessoas import RepositorioPessoasArquivos
from jobfinder.servicos import acompanhamento
from tests.conftest import ArmazemEmMemoria
from tests.unit.test_servico_candidatura import CODIGO, ambiente, preparar  # noqa: F401

HOJE = date(2026, 12, 20)


def _cand(
    enviada: str = "", retorno: str = "", followup: str = "", empresa: str = "Empresa Boa"
) -> Candidatura:
    a = Acompanhamento(enviada, retorno, "ok" if retorno else "", followup)
    return Candidatura("gupy-1", "pasta", empresa, "Atendente | SAC", "B", "https://x", a)


class TestDominio:
    def test_ler(self) -> None:
        assert ler_acompanhamento(None, "x") == Acompanhamento()
        lido = ler_acompanhamento(
            {"enviada_em": "2026-12-01", "retorno": "  chamou   para  entrevista "}, "x"
        )
        assert lido == Acompanhamento("2026-12-01", "", "chamou para entrevista", "")

    @pytest.mark.parametrize(
        ("dados", "erro"),
        [
            ([1], "objeto JSON"),
            ({"retorno": 1}, "'retorno' deve ser texto"),
            ({"enviada_em": "01/12"}, "AAAA-MM-DD"),
        ],
    )
    def test_ler_recusa(self, dados: object, erro: str) -> None:
        with pytest.raises(EntradaInvalida, match=erro):
            ler_acompanhamento(dados, "x")

    def test_data_valida(self) -> None:
        assert data_valida(" 2026-12-01 ", "d") == "2026-12-01" and data_valida("", "d") == ""

    @pytest.mark.parametrize(
        ("cand", "status", "passo"),
        [
            (_cand(), "preparada, falta enviar", "revisar e enviar; depois: python jf.py enviada gupy-1"),
            (_cand("2026-12-18"), "enviada em 2026-12-18", "esperar a resposta"),
            (_cand("2026-12-01"), "sem resposta há 19 dias", "python jf.py followup gupy-1"),
            (
                _cand("2026-12-01", followup="2026-12-19"),
                "sem resposta há 19 dias",
                "follow-up gerado em 2026-12-19",
            ),
            (_cand("2026-12-01", "2026-12-10"), "respondida em 2026-12-10", "ver a resposta da empresa"),
        ],
    )
    def test_status_e_proximo_passo(self, cand: Candidatura, status: str, passo: str) -> None:
        assert cand.status(HOJE) == status and cand.proximo_passo(HOJE).startswith(passo)

    def test_pendentes(self) -> None:
        velha, nova = _cand("2026-11-01"), _cand("2026-12-05")
        lista = [_cand(), _cand("2026-12-18"), nova, velha, _cand("2026-11-01", "2026-11-10")]
        assert pendentes(lista, HOJE) == [velha, nova]
        assert pendentes(lista, HOJE, dias=30) == [velha]

    def test_texto_do_acompanhamento(self) -> None:
        texto = texto_do_acompanhamento("Ana", [_cand(), _cand("2026-12-01")], HOJE)
        linhas = texto.splitlines()
        assert linhas[0] == "# Acompanhamento das candidaturas: Ana"
        assert linhas[-2].startswith("| 2026-12-01 | Empresa Boa | Atendente / SAC | B |")
        assert linhas[-1].startswith("| - | Empresa Boa |")

    def test_followup(self) -> None:
        perfil = {"nome": "Ana Lima", "contato": {"email": "ana@x.com", "telefone": ""}}
        texto = texto_do_followup(_cand("2026-12-01"), perfil)
        assert texto.startswith("Assunto: Acompanhamento da candidatura para Atendente | SAC")
        assert (
            "Atendente | SAC na empresa Empresa Boa no dia 01/12/2026" in texto
            and texto.rstrip().endswith("Ana Lima\nana@x.com")
        )
        for oculta in ("", "Confidencial", "Empresa não divulgada"):
            sem_empresa = texto_do_followup(_cand("2026-12-01", empresa=oculta), {})
            assert "Atendente | SAC no dia 01/12/2026" in sem_empresa


def test_fluxo_do_servico(ambiente: tuple[RepositorioPessoasArquivos, Pessoa, ArmazemEmMemoria]) -> None:  # noqa: F811
    repo, pessoa, _ = ambiente
    with pytest.raises(EntradaInvalida, match="Candidatura não encontrada"):
        acompanhamento.marcar_enviada(repo, pessoa, CODIGO, "", HOJE)
    dados = preparar(ambiente)
    pasta: Path = pessoa.pasta / "candidaturas" / dados.pasta

    todas, atrasadas = acompanhamento.acompanhar(repo, pessoa, HOJE)
    assert [c.codigo for c in todas] == [CODIGO] and atrasadas == []
    assert "preparada, falta enviar" in (pessoa.pasta / "acompanhamento.md").read_text(encoding="utf-8")
    with pytest.raises(EntradaInvalida, match="Marque antes"):
        acompanhamento.gerar_followup(repo, pessoa, CODIGO, HOJE)
    with pytest.raises(EntradaInvalida, match="ainda não foi marcada"):
        acompanhamento.registrar_retorno(repo, pessoa, CODIGO, "chamou", HOJE)
    with pytest.raises(EntradaInvalida, match="no futuro"):
        acompanhamento.marcar_enviada(repo, pessoa, CODIGO, "2027-01-01", HOJE)

    c = acompanhamento.marcar_enviada(repo, pessoa, CODIGO, "2026-12-01", HOJE)
    assert c.acompanhamento.enviada_em == "2026-12-01"
    _, atrasadas = acompanhamento.acompanhar(repo, pessoa, HOJE)
    assert [a.codigo for a in atrasadas] == [CODIGO]
    with pytest.raises(EntradaInvalida, match="1 ou mais"):
        acompanhamento.acompanhar(repo, pessoa, HOJE, 0)

    relativo = acompanhamento.gerar_followup(repo, pessoa, CODIGO, HOJE)
    assert relativo.endswith("/followup.md") and "01/12/2026" in (pasta / "followup.md").read_text(
        encoding="utf-8"
    )
    with pytest.raises(EntradaInvalida, match="Diga o que"):
        acompanhamento.registrar_retorno(repo, pessoa, CODIGO, "  ", HOJE)
    c = acompanhamento.registrar_retorno(repo, pessoa, CODIGO, "chamou para entrevista", HOJE)
    assert c.acompanhamento == Acompanhamento(
        "2026-12-01", "2026-12-20", "chamou para entrevista", "2026-12-20"
    )
    with pytest.raises(EntradaInvalida, match="já respondeu"):
        acompanhamento.gerar_followup(repo, pessoa, CODIGO, HOJE)

    (pasta / "acompanhamento.json").write_text("{quebrado", encoding="utf-8")
    with pytest.raises(EntradaInvalida, match="formato errado"):
        acompanhamento.acompanhar(repo, pessoa, HOJE)
