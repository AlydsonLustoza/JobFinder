"""Linha de comando do JobFinder. Monta as dependências e mostra as mensagens (via logging).

Uso:
  jf novo "Nome Completo"          cadastra uma pessoa e a deixa ativa
  jf lista                         mostra as pessoas e a etapa de cada uma
  jf usar <id>                     escolhe a pessoa ativa (aceita o começo do id)
  jf ativa                         mostra a pessoa ativa (sai com erro se não houver)
  jf curriculo                     encontra o currículo; converte DOCX e PDF para texto
  jf formulario [--refazer]        gera entrada/formulario.md (perguntas fixas do setup)
  jf preferencias                  lê o formulário respondido e grava a parte fixa do perfil.yml
  jf validar                       confere o perfil.yml (sai com erro 1 se houver ERRO)
  jf resumo                        mostra o perfil em linguagem simples
  jf buscar [fonte ...]            busca vagas para os cargos desejados e atualiza vagas/vagas.csv
  jf buscar --teste "cargo" --saida <pasta>
                                   busca de teste, sem pessoa ativa, gravando em <pasta>

`python jf.py ...` funciona igual.
"""

import argparse
import logging
import os
import sys
from collections.abc import Callable, Sequence
from datetime import date
from pathlib import Path

from jobfinder.dominio.erros import EntradaInvalida, ErroJobFinder
from jobfinder.dominio.perfil import cargos_desejados
from jobfinder.infra.armazem_vagas import ArmazemVagasArquivos
from jobfinder.infra.arquivos import ler_yaml
from jobfinder.infra.configuracao import ler_configuracao
from jobfinder.infra.documentos import docx_para_texto, pdf_para_texto
from jobfinder.infra.fontes import criar_fontes
from jobfinder.infra.navegador import NavegadorEducado, criar_sessao
from jobfinder.infra.repositorio_pessoas import RepositorioPessoasArquivos
from jobfinder.servicos import busca, pessoas, setup

log = logging.getLogger("jobfinder")
SAIDA_OK, SAIDA_ERRO, SAIDA_INESPERADA = 0, 1, 2


class _Formato(logging.Formatter):
    """Mensagem simples para a pessoa; no modo --debug, também nível, módulo e campos extras."""

    PADRAO = frozenset(vars(logging.makeLogRecord({})).keys()) | {"message", "asctime"}

    def __init__(self, debug: bool) -> None:
        super().__init__("%(levelname)s %(name)s: %(message)s" if debug else "%(message)s")
        self.debug = debug

    def format(self, record: logging.LogRecord) -> str:
        texto = super().format(record)
        if self.debug:
            extras = {k: v for k, v in vars(record).items() if k not in self.PADRAO}
            if extras:
                texto += " " + " ".join(f"{k}={v!r}" for k, v in extras.items())
        elif record.levelno >= logging.ERROR:
            texto = f"ERRO: {texto}"
        return texto


def configurar_logging(debug: bool) -> None:
    manipulador = logging.StreamHandler(sys.stdout)
    manipulador.setFormatter(_Formato(debug))
    raiz = logging.getLogger("jobfinder")
    raiz.handlers[:] = [manipulador]
    raiz.setLevel(logging.DEBUG if debug else logging.INFO)
    raiz.propagate = False
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")


def _raiz_padrao() -> Path:
    return Path(os.environ.get("JOBFINDER_RAIZ") or Path.cwd()).resolve()


# ---- comandos ---------------------------------------------------------------------------------------


def _novo(args: argparse.Namespace, repo: RepositorioPessoasArquivos) -> int:
    pessoa, conflito = pessoas.cadastrar(repo, " ".join(args.nome), date.today())
    if conflito:
        log.info("Atenção: já existe alguém com esse nome. Esta pessoa recebeu o id '%s'.", pessoa.id)
    log.info("Pessoa cadastrada e ativa: %s (id: %s)", pessoa.nome, pessoa.id)
    log.info("Coloque o currículo em: %s", pessoa.pasta / "entrada")
    return SAIDA_OK


def _lista(_: argparse.Namespace, repo: RepositorioPessoasArquivos) -> int:
    itens = pessoas.listar(repo)
    if not itens:
        log.info('Nenhuma pessoa cadastrada. Use: python jf.py novo "Nome Completo"')
        return SAIDA_OK
    for item in itens:
        marca = "→" if item.ativa else " "
        log.info("%s %-28s %-30s %s", marca, item.pessoa.id, item.pessoa.nome, item.etapa)
    if any(i.ativa for i in itens):
        log.info("\n→ = pessoa ativa")
    return SAIDA_OK


def _usar(args: argparse.Namespace, repo: RepositorioPessoasArquivos) -> int:
    pessoa = pessoas.usar(repo, " ".join(args.termo))
    log.info("Pessoa ativa: %s (id: %s)", pessoa.nome, pessoa.id)
    return SAIDA_OK


def _ativa(_: argparse.Namespace, repo: RepositorioPessoasArquivos) -> int:
    pessoa = pessoas.exigir_ativa(repo)
    log.info("Pessoa ativa: %s", pessoa.nome)
    log.info("id: %s", pessoa.id)
    log.info("pasta: pessoas/%s/", pessoa.id)
    log.info("etapa: %s", pessoas.etapa_de(repo, pessoa))
    return SAIDA_OK


def _curriculo(_: argparse.Namespace, repo: RepositorioPessoasArquivos) -> int:
    pessoa = pessoas.exigir_ativa(repo)
    preparado = pessoas.preparar_curriculo(repo, pessoa, {".docx": docx_para_texto, ".pdf": pdf_para_texto})
    log.info("%s", preparado.caminho.relative_to(repo.raiz).as_posix())
    if preparado.aviso:
        log.warning("Atenção: %s", preparado.aviso)
    return SAIDA_OK


def _formulario(args: argparse.Namespace, repo: RepositorioPessoasArquivos) -> int:
    pessoa = pessoas.exigir_ativa(repo)
    log.info("Pessoa: %s", pessoa.nome)
    relativo = setup.gerar_formulario(repo, pessoa, refazer=args.refazer)
    log.info("Formulário gravado: pessoas/%s/%s", pessoa.id, relativo)
    log.info("Próximo passo: a pessoa abre o arquivo, responde, salva, e depois: python jf.py preferencias")
    return SAIDA_OK


def _preferencias(_: argparse.Namespace, repo: RepositorioPessoasArquivos) -> int:
    pessoa = pessoas.exigir_ativa(repo)
    log.info("Pessoa: %s", pessoa.nome)
    modelo = ler_yaml(repo.raiz / "modelos" / "perfil-modelo.yml")
    if modelo is None:
        raise EntradaInvalida("Não encontrei modelos/perfil-modelo.yml na raiz do projeto.")
    resultado = setup.gravar_preferencias(repo, pessoa, modelo, date.today())
    log.info("Perfil gravado: pessoas/%s/perfil.yml", pessoa.id)
    if resultado.usou_habilidades:
        log.info("  habilidades do perfilador incluídas (entrada/habilidades.yml)")
    if resultado.respostas_gravadas:
        log.info("  resposta da pergunta 8 guardada em entrada/respostas.md")
    for aviso in resultado.validacao.avisos:
        log.info("  AVISO: %s", aviso)
    return SAIDA_OK


def _validar(_: argparse.Namespace, repo: RepositorioPessoasArquivos) -> int:
    pessoa = pessoas.exigir_ativa(repo)
    resultado = pessoas.validar(repo, pessoa)
    log.info("Perfil de %s:", pessoa.nome)
    for e in resultado.erros:
        log.info("  ERRO: %s", e)
    for a in resultado.avisos:
        log.info("  AVISO: %s", a)
    if not resultado.erros and not resultado.avisos:
        log.info("  OK")
    return SAIDA_OK if resultado.ok else SAIDA_ERRO


def _resumo(_: argparse.Namespace, repo: RepositorioPessoasArquivos) -> int:
    for linha in pessoas.resumo(repo, pessoas.exigir_ativa(repo)):
        log.info("%s", linha)
    return SAIDA_OK


def _pasta_de_teste(saida: Path, raiz: Path) -> Path:
    saida = saida.resolve()
    if saida == raiz or raiz / "pessoas" in (saida, *saida.parents):
        raise EntradaInvalida(
            "No modo de teste, a pasta de saída não pode ficar dentro de pessoas/ nem ser a raiz."
        )
    return saida / "vagas"


def _buscar(args: argparse.Namespace, repo: RepositorioPessoasArquivos) -> int:
    todas = criar_fontes()
    desconhecidas = [f for f in args.fontes if f not in todas]
    if desconhecidas:
        raise EntradaInvalida(
            f"Fonte desconhecida: {', '.join(desconhecidas)}. Disponíveis: {', '.join(todas)}."
        )
    fontes = {n: f for n, f in todas.items() if not args.fontes or n in args.fontes}

    if args.teste:
        if not args.saida:
            raise EntradaInvalida("No modo de teste, informe a pasta: --saida <pasta>")
        pasta_vagas, termos = _pasta_de_teste(Path(args.saida), repo.raiz), [args.teste]
        log.info("Busca de TESTE (sem pessoa ativa) para '%s'. Saída: %s", args.teste, pasta_vagas)
    else:
        pessoa = pessoas.exigir_ativa(repo)
        termos = cargos_desejados(pessoas.exigir_perfil(repo, pessoa))
        if not termos:
            raise EntradaInvalida(
                "O perfil não tem cargos_desejados: a busca ficaria sem direção. Atualize o perfil."
            )
        pasta_vagas = pessoa.pasta / "vagas"
        log.info("Pessoa: %s", pessoa.nome)
        log.info("Cargos buscados: %s", ", ".join(termos))

    config = ler_configuracao(repo.raiz)
    if not config.limite_diario:
        log.warning(
            "Atenção: limite de uma busca por dia DESLIGADO (modo de desenvolvimento, "
            "[tool.jobfinder] limite_diario = false). Religue antes de usar com pessoas reais."
        )
    armazem = ArmazemVagasArquivos(pasta_vagas, list(todas))
    sessao = criar_sessao()
    log.info("(pausa de 5 segundos entre cada página, para não sobrecarregar os sites)")
    try:
        resultados = busca.rodar_busca(
            fontes,
            lambda: NavegadorEducado(sessao),
            armazem,
            termos,
            hoje=date.today(),
            limite_diario=config.limite_diario,
        )
    finally:
        sessao.close()
    log.info("\nResultado por fonte:")
    for r in resultados:
        log.info("  %s: %s", r.fonte, r.descrever())
    total, novas = busca.atualizar_lista(armazem, date.today())
    log.info("\nLista de vagas (abre no Excel): %s", armazem.arquivo_da_lista)
    log.info("  %d vagas no total, %d novas nesta rodada.", total, novas)
    log.info(
        "  A nota (A a D) e os descartes entram quando 'jf.py filtrar' e 'jf.py nota' estiverem prontos."
    )
    return SAIDA_OK


Comando = Callable[[argparse.Namespace, RepositorioPessoasArquivos], int]


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="jf", description="JobFinder: busca de emprego assistida.")
    p.add_argument(
        "--debug", action="store_true", help="mostra detalhes técnicos (para quem mantém o sistema)"
    )
    sub = p.add_subparsers(dest="comando", required=True)

    def comando(nome: str, funcao: Comando, ajuda: str) -> argparse.ArgumentParser:
        s = sub.add_parser(nome, help=ajuda)
        s.set_defaults(funcao=funcao)
        return s

    comando("novo", _novo, "cadastra uma pessoa e a deixa ativa").add_argument("nome", nargs="+")
    comando("lista", _lista, "mostra as pessoas e a etapa de cada uma")
    comando("usar", _usar, "escolhe a pessoa ativa").add_argument("termo", nargs="+")
    comando("ativa", _ativa, "mostra a pessoa ativa")
    comando("curriculo", _curriculo, "encontra o currículo e converte DOCX e PDF para texto")
    f = comando("formulario", _formulario, "gera o formulário fixo do setup")
    f.add_argument("--refazer", action="store_true", help="gera de novo, apagando as respostas")
    comando("preferencias", _preferencias, "grava a parte fixa do perfil.yml a partir do formulário")
    comando("validar", _validar, "confere o perfil.yml")
    comando("resumo", _resumo, "mostra o perfil em linguagem simples")
    b = comando("buscar", _buscar, "busca vagas nas plataformas que não proíbem robôs")
    b.add_argument("fontes", nargs="*", help="gupy, 99jobs (padrão: todas)")
    b.add_argument("--teste", help="cargo para uma busca de teste, sem pessoa ativa")
    b.add_argument("--saida", help="pasta de saída da busca de teste")
    return p


def main(argv: Sequence[str] | None = None, raiz: Path | None = None) -> int:
    args = _parser().parse_args(argv)
    configurar_logging(args.debug)
    repo = RepositorioPessoasArquivos(raiz or _raiz_padrao())
    funcao: Comando = args.funcao
    try:
        return funcao(args, repo)
    except ErroJobFinder as e:
        log.error("%s", e)  # erro esperado: só a mensagem, sem stack trace
        return SAIDA_ERRO
    except Exception:  # última barreira: a pessoa nunca vê stack trace
        if args.debug:
            log.exception("Erro inesperado.")
        else:
            log.error("Erro inesperado. Rode de novo com --debug para ver os detalhes técnicos.")
        return SAIDA_INESPERADA
