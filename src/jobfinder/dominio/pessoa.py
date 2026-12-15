"""Pessoas atendidas pelo sistema: identificação e etapa do processo."""

from collections.abc import Collection
from dataclasses import dataclass
from pathlib import Path

from jobfinder.dominio.erros import EntradaInvalida, PessoaNaoEncontrada
from jobfinder.dominio.texto import gerar_id


@dataclass(frozen=True, slots=True)
class Pessoa:
    id: str
    nome: str
    pasta: Path


@dataclass(frozen=True, slots=True)
class SituacaoDaPasta:
    """O que já existe na pasta da pessoa. Usado para dizer em que etapa ela está."""

    tem_perfil: bool
    tem_curriculo_base: bool
    tem_lista_de_vagas: bool
    tem_curriculo_enviado: bool
    tem_formulario: bool = False


def etapa(situacao: SituacaoDaPasta) -> str:
    if situacao.tem_perfil and situacao.tem_curriculo_base:
        if situacao.tem_lista_de_vagas:
            return "perfil pronto, com vagas"
        return "perfil pronto, falta buscar vagas (jf.py buscar)"
    if situacao.tem_perfil:
        return "preferências gravadas, falta terminar o /setup (perfilador)"
    if situacao.tem_formulario:
        return "formulário gerado, falta responder e rodar jf.py preferencias"
    if situacao.tem_curriculo_enviado:
        return "currículo enviado, falta rodar /setup"
    return "falta colocar o currículo em entrada/"


def id_livre(nome: str, existentes: Collection[str]) -> tuple[str, bool]:
    """Escolhe o id da pessoa nova. Se já existir, usa nome-2, nome-3...
    Devolve (id, houve_conflito)."""
    base = gerar_id(nome)
    if not base:
        raise EntradaInvalida("Nome inválido: use letras ou números.")
    pid, n = base, 2
    while pid in existentes:
        pid, n = f"{base}-{n}", n + 1
    return pid, pid != base


def escolher_id(termo: str, existentes: Collection[str]) -> str:
    """Acha a pessoa pelo id completo ou pelo começo do id."""
    alvo = gerar_id(termo)
    if alvo in existentes:
        return alvo
    achados = sorted(p for p in existentes if p.startswith(alvo)) if alvo else []
    if not achados:
        raise PessoaNaoEncontrada(f"Ninguém encontrado com '{alvo}'. Veja os ids com: python jf.py lista")
    if len(achados) > 1:
        raise EntradaInvalida(
            f"Mais de uma pessoa combina com isso: {', '.join(achados)}. Use o id completo."
        )
    return achados[0]
