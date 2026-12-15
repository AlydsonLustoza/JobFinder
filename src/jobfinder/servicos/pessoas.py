"""Casos de uso das pessoas: cadastrar, listar, trocar a ativa, ver perfil e currículo."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from jobfinder.contratos import ConversorDeDocumento, RepositorioPessoas
from jobfinder.dominio import pessoa as regras
from jobfinder.dominio.erros import CurriculoNaoEncontrado, PerfilAusente, SemPessoaAtiva
from jobfinder.dominio.perfil import Validacao, linhas_do_resumo, validar_perfil
from jobfinder.dominio.pessoa import Pessoa, SituacaoDaPasta


@dataclass(frozen=True, slots=True)
class ItemDaLista:
    pessoa: Pessoa
    etapa: str
    ativa: bool


def cadastrar(repo: RepositorioPessoas, nome: str, hoje: date) -> tuple[Pessoa, bool]:
    """Cria a pessoa e a deixa ativa. Devolve (pessoa, id_mudou_por_conflito)."""
    pid, conflito = regras.id_livre(nome.strip(), repo.ids())
    pessoa = repo.criar(pid, nome.strip(), hoje)
    repo.definir_ativa(pid)
    return pessoa, conflito


def etapa_de(repo: RepositorioPessoas, pessoa: Pessoa) -> str:
    return regras.etapa(
        SituacaoDaPasta(
            tem_perfil=repo.existe(pessoa, "perfil.yml"),
            tem_curriculo_base=repo.existe(pessoa, "curriculo-base.md"),
            tem_formulario=repo.existe(pessoa, "entrada/formulario.md"),
            tem_lista_de_vagas=repo.existe(pessoa, "vagas/vagas.csv"),
            tem_curriculo_enviado=bool(repo.curriculos(pessoa)),
        )
    )


def listar(repo: RepositorioPessoas) -> list[ItemDaLista]:
    ativa = repo.id_ativo()
    return [
        ItemDaLista(p, etapa_de(repo, p), p.id == ativa)
        for p in (repo.carregar(pid) for pid in sorted(repo.ids()))
    ]


def usar(repo: RepositorioPessoas, termo: str) -> Pessoa:
    pid = regras.escolher_id(termo, repo.ids())
    repo.definir_ativa(pid)
    return repo.carregar(pid)


def exigir_ativa(repo: RepositorioPessoas) -> Pessoa:
    pid = repo.id_ativo()
    if not pid or pid not in repo.ids():
        raise SemPessoaAtiva(
            "Nenhuma pessoa ativa. Use: python jf.py lista  e depois  python jf.py usar <id>  "
            '(ou  python jf.py novo "Nome").'
        )
    return repo.carregar(pid)


def exigir_perfil(repo: RepositorioPessoas, pessoa: Pessoa) -> dict[str, Any]:
    perfil = repo.ler_perfil(pessoa)
    if perfil is None:
        raise PerfilAusente(f"Ainda não existe perfil.yml para {pessoa.nome}. Rode /setup.")
    return perfil


def validar(repo: RepositorioPessoas, pessoa: Pessoa) -> Validacao:
    return validar_perfil(exigir_perfil(repo, pessoa))


def resumo(repo: RepositorioPessoas, pessoa: Pessoa) -> list[str]:
    return linhas_do_resumo(exigir_perfil(repo, pessoa))


@dataclass(frozen=True, slots=True)
class CurriculoPreparado:
    caminho: Path  # o arquivo que a IA deve ler
    aviso: str | None = None


# Menos letras que isso num PDF quer dizer que ele é uma imagem (escaneado ou foto).
MINIMO_DE_LETRAS_NO_PDF = 200


def preparar_curriculo(
    repo: RepositorioPessoas, pessoa: Pessoa, conversores: Mapping[str, ConversorDeDocumento]
) -> CurriculoPreparado:
    """Acha o currículo da pessoa; DOCX e PDF viram entrada/curriculo.txt.

    ``conversores`` liga a extensão (ex.: ".pdf") à função que extrai o texto.
    PDF sem texto (escaneado) não é convertido: a IA lê o próprio PDF."""
    achados = repo.curriculos(pessoa)
    if not achados:
        raise CurriculoNaoEncontrado(
            f"Nenhum currículo em pessoas/{pessoa.id}/entrada/ (aceita PDF, DOCX, MD ou TXT)."
        )
    if len(achados) > 1:
        nomes = "\n".join(f"  {p.name}" for p in achados)
        raise CurriculoNaoEncontrado(
            f"Há mais de um currículo. Deixe só um em entrada/ ou pergunte qual usar:\n{nomes}"
        )
    cv = achados[0]
    converter = conversores.get(cv.suffix.lower())
    if converter is None:
        return CurriculoPreparado(cv)
    texto = converter(cv)
    if cv.suffix.lower() == ".pdf" and len("".join(texto.split())) < MINIMO_DE_LETRAS_NO_PDF:
        return CurriculoPreparado(
            cv,
            "O PDF parece ser uma imagem (escaneado ou foto), sem texto para copiar. "
            "A IA vai ler o PDF diretamente; confira com atenção o que ela extrair.",
        )
    repo.gravar_texto(pessoa, "entrada/curriculo.txt", texto)
    return CurriculoPreparado(pessoa.pasta / "entrada" / "curriculo.txt")
