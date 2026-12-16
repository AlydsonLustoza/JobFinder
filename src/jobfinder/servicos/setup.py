"""Casos de uso do setup feitos por script: gerar o formulário e gravar as preferências no perfil."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from typing import Any

from jobfinder.contratos import RepositorioPessoas
from jobfinder.dominio import formulario as regras
from jobfinder.dominio.erros import EntradaInvalida
from jobfinder.dominio.nota import registrar_resposta
from jobfinder.dominio.origem import (
    SECAO_DE_CONTROLE,
    ResultadoOrigem,
    Vocabulario,
    conferir_origem,
    montar_origens,
    sem_secao,
    texto_da_conferencia_base,
)
from jobfinder.dominio.perfil import Validacao, validar_perfil
from jobfinder.dominio.pessoa import Pessoa

FORMULARIO = "entrada/formulario.md"
RESPOSTAS = "entrada/respostas.md"
HABILIDADES = "entrada/habilidades.yml"
CURRICULO_BASE = "curriculo-base.md"
CONFERENCIA_BASE = "entrada/conferencia-base.md"
CABECALHO_RESPOSTAS = (
    "# Respostas da pessoa\n\n"
    "Tudo o que a pessoa respondeu, com a data e a rodada. Vale como origem dos dados, "
    "como o currículo base.\n"
)


@dataclass(frozen=True, slots=True)
class ResultadoPreferencias:
    validacao: Validacao
    respostas_gravadas: bool  # a pergunta 8 foi para entrada/respostas.md
    usou_habilidades: bool  # entrada/habilidades.yml (do perfilador) entrou no perfil


def _texto_do_curriculo(repo: RepositorioPessoas, pessoa: Pessoa) -> str:
    if texto := repo.ler_texto(pessoa, "entrada/curriculo.txt"):
        return texto
    textos = [cv for cv in repo.curriculos(pessoa) if cv.suffix.lower() in {".md", ".txt"}]
    return (repo.ler_texto(pessoa, f"entrada/{textos[0].name}") or "") if len(textos) == 1 else ""


def gerar_formulario(repo: RepositorioPessoas, pessoa: Pessoa, *, refazer: bool = False) -> str:
    """Grava entrada/formulario.md, já preenchido com o perfil atual e o óbvio do currículo.
    Devolve o caminho relativo à pasta da pessoa."""
    if repo.existe(pessoa, FORMULARIO) and not refazer:
        raise EntradaInvalida(
            f"Já existe {FORMULARIO}. Se a pessoa já respondeu, rode: python jf.py preferencias. "
            "Para gerar um novo (as respostas atuais se perdem), use: python jf.py formulario --refazer"
        )
    valores = {
        **regras.dados_do_curriculo(_texto_do_curriculo(repo, pessoa)),
        **regras.valores_do_perfil(repo.ler_perfil(pessoa) or {}),
    }
    repo.gravar_texto(pessoa, FORMULARIO, regras.renderizar(pessoa.nome, valores))
    return FORMULARIO


def _guardar_resposta_livre(repo: RepositorioPessoas, pessoa: Pessoa, texto: str, hoje: date) -> bool:
    if not texto:
        return False
    atual = repo.ler_texto(pessoa, RESPOSTAS) or CABECALHO_RESPOSTAS
    if texto.strip() in atual:  # rodar preferencias de novo não duplica a resposta
        return False
    bloco = regras.bloco_de_respostas(
        hoje.isoformat(), "formulário do setup, pergunta 8 (experiências fora do currículo)", texto
    )
    repo.gravar_texto(pessoa, RESPOSTAS, atual.rstrip("\n") + "\n" + bloco)
    return True


def gravar_preferencias(
    repo: RepositorioPessoas, pessoa: Pessoa, modelo: Mapping[str, Any], hoje: date
) -> ResultadoPreferencias:
    """Lê o formulário respondido e grava perfil.yml: a parte fixa vem do formulário, as listas de
    habilidades vêm de entrada/habilidades.yml (se o perfilador já gravou). Nada é gravado se houver erro."""
    texto = repo.ler_texto(pessoa, FORMULARIO)
    if texto is None:
        raise EntradaInvalida("Ainda não há formulário. Rode primeiro: python jf.py formulario")
    respostas = regras.ler_formulario(texto)
    perfil = regras.aplicar_no_perfil(repo.ler_perfil(pessoa) or modelo, respostas)
    perfil["nome"] = pessoa.nome
    habilidades = repo.ler_yaml(pessoa, HABILIDADES)
    if habilidades is not None:
        perfil = regras.aplicar_habilidades(perfil, habilidades)
    validacao = validar_perfil(perfil)
    if not validacao.ok:
        raise EntradaInvalida(
            "O perfil montado a partir do formulário tem erros (nada foi gravado):\n"
            + "\n".join(f"  - {e}" for e in validacao.erros)
        )
    repo.gravar_perfil(pessoa, perfil)
    gravou = _guardar_resposta_livre(repo, pessoa, respostas.livre, hoje)
    return ResultadoPreferencias(validacao, gravou, habilidades is not None)


# ---- respostas às perguntas sobre as vagas (fase 3) ----------------------------------------------------

REQUISITOS_RESPONDIDOS = "entrada/requisitos.yml"


def ler_respondidos(repo: RepositorioPessoas, pessoa: Pessoa) -> dict[str, Any]:
    return repo.ler_yaml(pessoa, REQUISITOS_RESPONDIDOS) or {}


def responder(
    repo: RepositorioPessoas, pessoa: Pessoa, requisito: str, *, tem: bool, detalhes: str, hoje: date
) -> None:
    """Grava a resposta da pessoa sobre um requisito: o texto em respostas.md (vale como origem para o
    currículo) e o sim/não em entrada/requisitos.yml (para o script refazer as notas)."""
    requisito = " ".join(requisito.split())
    novo_yml = registrar_resposta(ler_respondidos(repo, pessoa), requisito, tem)  # valida o nome
    detalhe = " ".join(detalhes.split())
    linha = f"- {requisito}: {'sim' if tem else 'não'}." + (f" {detalhe}" if detalhe else "")
    atual = repo.ler_texto(pessoa, RESPOSTAS) or CABECALHO_RESPOSTAS
    bloco = regras.bloco_de_respostas(hoje.isoformat(), "perguntas sobre as vagas", linha)
    repo.gravar_texto(pessoa, RESPOSTAS, atual.rstrip("\n") + "\n" + bloco)
    repo.gravar_texto(pessoa, REQUISITOS_RESPONDIDOS, novo_yml)


# ---- trava contra invenção no curriculo-base.md ------------------------------------------------------


def conferir_base(repo: RepositorioPessoas, pessoa: Pessoa, hoje: date) -> ResultadoOrigem:
    """Confere o curriculo-base.md escrito pelo perfilador: todo nome, número, data, e-mail e site
    precisa estar no currículo original, nas respostas ou no formulário. Grava entrada/conferencia-base.md."""
    base = repo.ler_texto(pessoa, CURRICULO_BASE)
    if not base:
        raise EntradaInvalida("Ainda não há curriculo-base.md. Rode o /setup (perfilador, etapa gerar).")
    original = _texto_do_curriculo(repo, pessoa)
    if not original:
        raise EntradaInvalida(
            "Não achei o texto do currículo original (entrada/curriculo.txt). Rode: python jf.py curriculo. "
            "Se o currículo é um PDF de imagem, a conferência do currículo base fica manual."
        )
    perfil = repo.ler_perfil(pessoa) or {}
    origens = montar_origens(original, repo.ler_texto(pessoa, RESPOSTAS) or "", perfil)
    cargos = " ".join(str(c) for c in perfil.get("cargos_desejados") or [])
    resultado = conferir_origem(
        sem_secao(base, SECAO_DE_CONTROLE),
        "currículo base",
        origens,
        extras=Vocabulario.de_texto(cargos),  # os cargos desejados (formulário) podem ir no Objetivo
        secoes_com_extras=("Objetivo",),
    )
    repo.gravar_texto(pessoa, CONFERENCIA_BASE, texto_da_conferencia_base(resultado, hoje.isoformat()))
    return resultado
