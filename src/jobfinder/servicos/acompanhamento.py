"""Casos de uso da fase 5 feitos por script: registrar o envio e a resposta da empresa, listar as
candidaturas pendentes (refazendo acompanhamento.md) e gerar o rascunho de follow-up."""

import json
from dataclasses import replace
from datetime import date

from jobfinder.contratos import RepositorioPessoas
from jobfinder.dominio.acompanhamento import (
    DIAS_PARA_FOLLOWUP,
    Acompanhamento,
    Candidatura,
    data_valida,
    ler_acompanhamento,
    pendentes,
    texto_do_acompanhamento,
    texto_do_followup,
)
from jobfinder.dominio.candidatura import CODIGO_GERAL, PASTA_CANDIDATURAS
from jobfinder.dominio.erros import EntradaInvalida
from jobfinder.dominio.pessoa import Pessoa
from jobfinder.servicos.candidatura import achar_candidatura, ler_candidatura

ACOMPANHAMENTO_JSON = "acompanhamento.json"
ACOMPANHAMENTO_MD = "acompanhamento.md"
FOLLOWUP_MD = "followup.md"


def _relativo(pasta: str, arquivo: str) -> str:
    return f"{PASTA_CANDIDATURAS}/{pasta}/{arquivo}"


def _ler(repo: RepositorioPessoas, pessoa: Pessoa, pasta: str) -> Acompanhamento:
    relativo = _relativo(pasta, ACOMPANHAMENTO_JSON)
    texto = repo.ler_texto(pessoa, relativo)
    if texto is None:
        return Acompanhamento()
    try:
        conteudo = json.loads(texto)
    except json.JSONDecodeError as e:
        raise EntradaInvalida(f"{relativo} está com o formato errado (JSON).") from e
    return ler_acompanhamento(conteudo, relativo)


def _gravar(repo: RepositorioPessoas, pessoa: Pessoa, pasta: str, dados: Acompanhamento) -> None:
    texto = json.dumps(dados.para_dict(), ensure_ascii=False, indent=2)
    repo.gravar_texto(pessoa, _relativo(pasta, ACOMPANHAMENTO_JSON), texto)


def _candidatura(repo: RepositorioPessoas, pessoa: Pessoa, pasta: str) -> Candidatura:
    dados = ler_candidatura(repo, pessoa, pasta)
    v = dados.vaga
    return Candidatura(
        dados.codigo, pasta, v.empresa, dados.cargo_curto, dados.nota, v.link, _ler(repo, pessoa, pasta)
    )


def ler_todas(repo: RepositorioPessoas, pessoa: Pessoa) -> list[Candidatura]:
    """Todas as candidaturas preparadas, sem gravar nada (o currículo geral não é candidatura)."""
    return [
        _candidatura(repo, pessoa, p) for p in repo.pastas(pessoa, PASTA_CANDIDATURAS) if p != CODIGO_GERAL
    ]


def marcar_enviada(
    repo: RepositorioPessoas, pessoa: Pessoa, alvo: str, quando: str, hoje: date
) -> Candidatura:
    """A pessoa conta que enviou a candidatura (o envio é sempre manual). ``quando`` vazio = hoje."""
    pasta = achar_candidatura(repo, pessoa, alvo)
    enviada = data_valida(quando, "data") or hoje.isoformat()
    if enviada > hoje.isoformat():
        raise EntradaInvalida(f"A data do envio ({enviada}) está no futuro.")
    _gravar(repo, pessoa, pasta, replace(_ler(repo, pessoa, pasta), enviada_em=enviada))
    return _candidatura(repo, pessoa, pasta)


def registrar_retorno(
    repo: RepositorioPessoas, pessoa: Pessoa, alvo: str, texto: str, hoje: date
) -> Candidatura:
    """A empresa respondeu (entrevista, recusa, teste...): grava o que a pessoa contou."""
    resposta = " ".join(texto.split())
    if not resposta:
        raise EntradaInvalida('Diga o que a empresa respondeu (ex.: "chamou para entrevista dia 20").')
    pasta = achar_candidatura(repo, pessoa, alvo)
    atual = _ler(repo, pessoa, pasta)
    if not atual.enviada_em:
        raise EntradaInvalida(
            f"Essa candidatura ainda não foi marcada como enviada: python jf.py enviada {alvo}"
        )
    _gravar(repo, pessoa, pasta, replace(atual, retorno_em=hoje.isoformat(), retorno=resposta))
    return _candidatura(repo, pessoa, pasta)


def acompanhar(
    repo: RepositorioPessoas, pessoa: Pessoa, hoje: date, dias: int = DIAS_PARA_FOLLOWUP
) -> tuple[list[Candidatura], list[Candidatura]]:
    """Refaz acompanhamento.md com todas as candidaturas. Devolve (todas, pendentes)."""
    if dias < 1:
        raise EntradaInvalida("O número de dias deve ser 1 ou mais.")
    todas = ler_todas(repo, pessoa)
    repo.gravar_texto(pessoa, ACOMPANHAMENTO_MD, texto_do_acompanhamento(pessoa.nome, todas, hoje, dias))
    return todas, pendentes(todas, hoje, dias)


def gerar_followup(repo: RepositorioPessoas, pessoa: Pessoa, alvo: str, hoje: date) -> str:
    """Grava candidaturas/<pasta>/followup.md (rascunho por modelo, sem IA). Devolve o caminho relativo."""
    pasta = achar_candidatura(repo, pessoa, alvo)
    candidatura = _candidatura(repo, pessoa, pasta)
    a = candidatura.acompanhamento
    if not a.enviada_em:
        raise EntradaInvalida(
            f"Marque antes quando a pessoa enviou: python jf.py enviada {alvo} [AAAA-MM-DD]"
        )
    if a.retorno_em:
        raise EntradaInvalida(f"A empresa já respondeu em {a.retorno_em}: {a.retorno}")
    relativo = _relativo(pasta, FOLLOWUP_MD)
    repo.gravar_texto(pessoa, relativo, texto_do_followup(candidatura, repo.ler_perfil(pessoa) or {}))
    _gravar(repo, pessoa, pasta, replace(a, followup_em=hoje.isoformat()))
    return relativo
