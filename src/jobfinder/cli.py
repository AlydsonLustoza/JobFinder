"""Linha de comando do JobFinder. Monta as dependências e mostra as mensagens (via logging).

Uso:
  jf novo "Nome Completo"          cadastra uma pessoa e a deixa ativa
  jf lista                         mostra as pessoas e a etapa de cada uma
  jf usar <id>                     escolhe a pessoa ativa (aceita o começo do id)
  jf ativa                         mostra a pessoa ativa (sai com erro se não houver)
  jf guia                          mostra o que falta fazer e o próximo passo (não grava nada)
  jf perguntas                     faz no terminal as perguntas pendentes e grava cada resposta
  jf curriculo                     encontra o currículo; converte DOCX e PDF para texto
  jf formulario [--refazer]        gera entrada/formulario.md (perguntas fixas do setup)
  jf preferencias                  lê o formulário respondido e grava a parte fixa do perfil.yml
  jf validar                       confere o perfil.yml (sai com erro 1 se houver ERRO)
  jf resumo                        mostra o perfil em linguagem simples
  jf buscar [fonte ...]            busca vagas para os cargos desejados, completa as da 99jobs e filtra
  jf filtrar                       aplica os filtros de novo (ex.: depois de mudar o perfil)
  jf link <endereço>               lê a página de uma vaga achada pela pessoa e filtra
  jf triar                         prepara as vagas que o leitor-vagas (IA) ainda não leu, em lotes
  jf nota                          soma a nota (0 a 100) das vagas lidas e grava vagas/perguntas.md
  jf responder "<requisito>" sim|nao [detalhes]
                                   grava a resposta da pessoa (respostas.md e requisitos.yml)
  jf preparar                      mostra as vagas boas (nota acima de 60), com o código de cada uma
  jf preparar <código> [...] [--forcar]
                                   cria a pasta da candidatura e o vaga.md (--boas: todas as boas)
  jf conferir <código>             checagens fixas do currículo e da mensagem -> conferencia.md
  jf confirmar "<dado>" sim|nao [detalhes] [--vaga <código>]
                                   grava a resposta da pessoa sobre um dado sem origem
  jf docx <código>                 gera o curriculo.docx da candidatura
  jf conferir-base                 trava contra invenção no curriculo-base.md -> entrada/conferencia-base.md
  jf enviada <código> [AAAA-MM-DD] registra que a pessoa enviou a candidatura (padrão: hoje)
  jf retorno <código> "<resposta>" registra o que a empresa respondeu
  jf pendentes [--dias N]          candidaturas sem resposta há mais de N dias; refaz acompanhamento.md
  jf followup <código>             rascunho de follow-up por modelo (sem IA) -> followup.md
  jf buscar --teste "cargo" --saida <pasta>
                                   busca de teste, sem pessoa ativa, gravando em <pasta>

`python jf.py ...` funciona igual.
"""

import argparse
import logging
import os
import sys
from collections.abc import Callable, Sequence
from datetime import date, datetime
from pathlib import Path
from typing import Any

from jobfinder.dominio.acompanhamento import DIAS_PARA_FOLLOWUP
from jobfinder.dominio.erros import EntradaInvalida, ErroJobFinder
from jobfinder.dominio.filtros import criterios_de, recortes_da_busca
from jobfinder.dominio.guia import QUEM_TEXTO, Pendencias, Situacao, proximos_passos
from jobfinder.dominio.nota import NOTA_BOA
from jobfinder.dominio.perfil import TEXTO, cargos_desejados
from jobfinder.dominio.pessoa import Pessoa
from jobfinder.dominio.vaga import PaginaDeVaga
from jobfinder.infra.armazem_vagas import ArmazemVagasArquivos
from jobfinder.infra.arquivos import ler_yaml
from jobfinder.infra.configuracao import ler_configuracao
from jobfinder.infra.corretor import CorretorLanguageTool
from jobfinder.infra.documentos import docx_para_texto, pdf_para_texto
from jobfinder.infra.docx_curriculo import gravar_curriculo_docx
from jobfinder.infra.fontes import criar_fontes
from jobfinder.infra.fontes.pagina_vaga import interpretar as ler_pagina_de_vaga
from jobfinder.infra.municipios import carregar_municipios
from jobfinder.infra.navegador import NavegadorEducado, criar_sessao
from jobfinder.infra.repositorio_pessoas import RepositorioPessoasArquivos
from jobfinder.servicos import acompanhamento, busca, candidatura, filtro, guia, pessoas, setup
from jobfinder.versao import versao

TAMANHO_DO_LOTE = 20  # vagas por chamada do leitor-vagas (seção 8.1 do plano)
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


def _pessoa_ativa(repo: RepositorioPessoasArquivos) -> Pessoa:
    """Pessoa ativa (erro se não houver), já anunciada na tela."""
    pessoa = pessoas.exigir_ativa(repo)
    log.info("Pessoa: %s", pessoa.nome)
    return pessoa


def _pessoa_com_perfil(repo: RepositorioPessoasArquivos) -> tuple[Pessoa, dict[str, Any]]:
    """Pessoa ativa e o perfil dela (erro se faltar algum), já anunciada na tela."""
    pessoa = pessoas.exigir_ativa(repo)
    perfil = pessoas.exigir_perfil(repo, pessoa)
    log.info("Pessoa: %s", pessoa.nome)
    return pessoa, perfil


def _filtrar_da_pessoa(
    repo: RepositorioPessoasArquivos, pessoa: Pessoa, perfil: dict[str, Any]
) -> tuple[filtro.ResultadoFiltro, ArmazemVagasArquivos]:
    """Aplica os filtros e a nota às vagas guardadas da pessoa."""
    armazem = _armazem(pessoa.pasta / "vagas")
    return _rodar_filtro(armazem, perfil, setup.ler_respondidos(repo, pessoa)), armazem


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
    pessoa = _pessoa_ativa(repo)
    preparado = pessoas.preparar_curriculo(repo, pessoa, {".docx": docx_para_texto, ".pdf": pdf_para_texto})
    log.info("Currículo lido: %s", preparado.caminho.relative_to(repo.raiz).as_posix())
    if preparado.aviso:
        log.warning("Atenção: %s", preparado.aviso)
    return SAIDA_OK


def _formulario(args: argparse.Namespace, repo: RepositorioPessoasArquivos) -> int:
    pessoa = _pessoa_ativa(repo)
    relativo = setup.gerar_formulario(repo, pessoa, refazer=args.refazer)
    log.info("Formulário gravado: pessoas/%s/%s", pessoa.id, relativo)
    log.info("Próximo passo: a pessoa abre o arquivo, responde, salva, e depois: python jf.py preferencias")
    return SAIDA_OK


def _preferencias(_: argparse.Namespace, repo: RepositorioPessoasArquivos) -> int:
    pessoa = _pessoa_ativa(repo)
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
        perfil: dict[str, Any] = {}
        respondidos: dict[str, Any] = {}
        pasta_vagas, termos = _pasta_de_teste(Path(args.saida), repo.raiz), [args.teste]
        log.info("Busca de TESTE (sem pessoa ativa) para '%s'. Saída: %s", args.teste, pasta_vagas)
    else:
        pessoa = pessoas.exigir_ativa(repo)
        perfil = pessoas.exigir_perfil(repo, pessoa)
        respondidos = setup.ler_respondidos(repo, pessoa)
        termos = cargos_desejados(perfil)
        if not termos:
            raise EntradaInvalida(
                "O perfil não tem cargos_desejados: a busca ficaria sem direção. Atualize o perfil."
            )
        pasta_vagas = pessoa.pasta / "vagas"
        log.info("Pessoa: %s", pessoa.nome)
        log.info("Termos buscados (%d): %s", len(termos), ", ".join(termos))

    recortes = recortes_da_busca(criterios_de(perfil))
    for recorte in recortes:
        if recorte.modalidades or recorte.estado:
            log.info(
                "Filtro do próprio site: só vagas %s%s.",
                " ou ".join(TEXTO[m] for m in sorted(recorte.modalidades)) or "de qualquer modalidade",
                f" em {recorte.estado}" if recorte.estado else "",
            )
    config = ler_configuracao(repo.raiz)
    armazem = _armazem(pasta_vagas)
    sessao = criar_sessao()
    log.info(
        "(até %d páginas por termo em cada site, com pausa de 5 segundos entre uma página e outra)",
        config.paginas_por_cargo,
    )
    try:
        resultados = busca.rodar_busca(
            fontes,
            lambda: NavegadorEducado(sessao),
            armazem,
            termos,
            hoje=date.today(),
            recortes=recortes,
            paginas=config.paginas_por_cargo,
        )
        log.info("\nResultado por fonte:")
        for r in resultados:
            log.info("  %s: %s", r.fonte, r.descrever())
        if args.teste:
            total, novas = busca.atualizar_lista(armazem, date.today())
            log.info("\nLista de vagas (sem filtro, teste): %s", armazem.arquivo_da_lista)
            log.info("  %d vagas no total, %d novas nesta rodada.", total, novas)
            return SAIDA_OK
        if "99jobs" in fontes:
            _completar_99jobs(armazem, NavegadorEducado(sessao), perfil)
    finally:
        sessao.close()
    _mostrar_filtro(_rodar_filtro(armazem, perfil, respondidos), armazem)
    return SAIDA_OK


def _rodar_filtro(
    armazem: ArmazemVagasArquivos, perfil: dict[str, Any], respondidos: dict[str, Any]
) -> filtro.ResultadoFiltro:
    return filtro.filtrar(
        armazem,
        perfil,
        date.today(),
        datetime.now,
        municipios=carregar_municipios(),
        respondidos=respondidos,
    )


def _armazem(pasta_vagas: Path) -> ArmazemVagasArquivos:
    return ArmazemVagasArquivos(pasta_vagas, [*criar_fontes(), filtro.FONTE_LINK])


def _completar_99jobs(
    armazem: ArmazemVagasArquivos, navegador: NavegadorEducado, perfil: dict[str, Any]
) -> None:
    def ler(url: str) -> PaginaDeVaga:
        return ler_pagina_de_vaga(navegador.pegar(url))

    r = filtro.completar_99jobs(armazem, ler, perfil, date.today(), municipios=carregar_municipios())
    if r.lidas or r.sem_dados or r.problema:
        log.info(
            "  99jobs: abri %d páginas de vaga (%d com a descrição, %d sem os dados).",
            r.lidas + r.sem_dados,
            r.lidas,
            r.sem_dados,
        )
    if r.faltaram:
        log.info("  99jobs: %d páginas ficaram para a próxima rodada (limite por rodada).", r.faltaram)
    if r.problema:
        log.warning("  99jobs: %s", r.problema)


def _mostrar_filtro(r: filtro.ResultadoFiltro, armazem: ArmazemVagasArquivos) -> None:
    log.info("\nFiltro (regras fixas, sem IA):")
    log.info("  %d vagas boas para avaliar", r.contar("candidata"))
    log.info("  %d vagas para conferir (status 'verificar'; veja a coluna Alertas)", r.contar("verificar"))
    log.info(
        "  %d vagas descartadas e %d repetidas (motivo em descartadas.csv)",
        r.contar("descartada"),
        r.repetidas,
    )
    for motivo, quantas in r.motivos.most_common():
        log.info("    - %s: %d", motivo, quantas)
    _mostrar_notas(r)
    log.info("\nLista de vagas (abre no Excel): %s", armazem.arquivo_da_lista)
    log.info("  %d vagas novas na lista nesta rodada.", r.novas_na_lista)


def _mostrar_notas(r: filtro.ResultadoFiltro) -> None:
    faixas = r.faixas()
    descartadas_pela_leitura = sum(1 for n in r.notas if n.descarte)
    if descartadas_pela_leitura:
        log.info(
            "  %d vagas descartadas pelo que a IA leu no texto (motivo em descartadas.csv)",
            descartadas_pela_leitura,
        )
    if faixas or r.perguntar():
        log.info("\nNota de 0 a 100 (leitura da IA + regras fixas):")
        log.info(
            "  boas (acima de %d): %d   abaixo: %d", NOTA_BOA, faixas.get("boas", 0), faixas.get("abaixo", 0)
        )
        if r.perguntar():
            log.info(
                "  %d vagas esperando resposta da pessoa (status 'perguntar'; veja perguntas.md)",
                r.perguntar(),
            )
    if r.sem_leitura:
        log.info("  %d vagas ainda sem leitura da IA: rode /triar (ou 'jf.py triar').", len(r.sem_leitura))
    if r.sem_descricao:
        log.info(
            "  %d vagas sem descrição: não dá para a IA ler; abra o link (status 'verificar').",
            r.sem_descricao,
        )
    for problema in r.problemas:
        log.warning("  Avaliação ignorada (refazer com /triar): %s", problema)


def _filtrar(_: argparse.Namespace, repo: RepositorioPessoasArquivos) -> int:
    pessoa, perfil = _pessoa_com_perfil(repo)
    _mostrar_filtro(*_filtrar_da_pessoa(repo, pessoa, perfil))
    return SAIDA_OK


def _triar(args: argparse.Namespace, repo: RepositorioPessoasArquivos) -> int:
    pessoa, perfil = _pessoa_com_perfil(repo)
    if not args.sem_internet:
        # Regra (decisão do usuário, 2026-12-17): antes da IA ler e de qualquer pergunta, tentar ler com
        # robô a página das vagas que vieram sem texto (só onde há robô: hoje, a 99jobs).
        sessao = criar_sessao()
        try:
            _completar_99jobs(_armazem(pessoa.pasta / "vagas"), NavegadorEducado(sessao), perfil)
        finally:
            sessao.close()
    resultado, armazem = _filtrar_da_pessoa(repo, pessoa, perfil)
    nomes = filtro.preparar_leitura(armazem, resultado)
    if not nomes:
        log.info("Nenhuma vaga esperando leitura da IA. Para ver as notas: python jf.py nota")
        return SAIDA_OK
    log.info("%d vagas para o leitor-vagas (arquivos em vagas/avaliacao/entrada/):", len(nomes))
    for i in range(0, len(nomes), TAMANHO_DO_LOTE):
        lote = nomes[i : i + TAMANHO_DO_LOTE]
        log.info("  lote %d: %s", i // TAMANHO_DO_LOTE + 1, " ".join(lote))
    log.info("Depois da leitura: python jf.py nota")
    return SAIDA_OK


def _nota(_: argparse.Namespace, repo: RepositorioPessoasArquivos) -> int:
    pessoa, perfil = _pessoa_com_perfil(repo)
    resultado, armazem = _filtrar_da_pessoa(repo, pessoa, perfil)
    _mostrar_filtro(resultado, armazem)
    if resultado.perguntar():
        log.info("Perguntas para a pessoa: %s", armazem.pasta / "perguntas.md")
    return SAIDA_OK


def _responder(args: argparse.Namespace, repo: RepositorioPessoasArquivos) -> int:
    pessoa = _pessoa_ativa(repo)
    tem = _sim_ou_nao(args.resposta)
    setup.responder(
        repo, pessoa, args.requisito, tem=tem, detalhes=" ".join(args.detalhes), hoje=date.today()
    )
    log.info(
        "Resposta gravada em entrada/respostas.md e entrada/requisitos.yml: %s = %s.",
        args.requisito,
        "sim" if tem else "não",
    )
    log.info("Para refazer as notas: python jf.py nota")
    return SAIDA_OK


def _link(args: argparse.Namespace, repo: RepositorioPessoasArquivos) -> int:
    pessoa, perfil = _pessoa_com_perfil(repo)
    armazem = _armazem(pessoa.pasta / "vagas")
    sessao = criar_sessao()
    try:
        navegador = NavegadorEducado(sessao)
        vaga, organizada = filtro.colar_link(
            armazem, lambda url: ler_pagina_de_vaga(navegador.pegar(url)), args.endereco, datetime.now
        )
    finally:
        sessao.close()
    log.info("Vaga lida: %s%s", vaga.titulo, f" ({vaga.empresa})" if vaga.empresa else "")
    if not organizada:
        log.warning("Atenção: a página não tinha os dados organizados da vaga; guardei o texto da página.")
    resultado = _rodar_filtro(armazem, perfil, setup.ler_respondidos(repo, pessoa))
    situacao = next((a for a in resultado.avaliacoes if a.vaga.link == vaga.link), None)
    if situacao is None:
        log.info("Resultado: é a mesma vaga de outra que já estava na lista (veja descartadas.csv).")
    elif situacao.descarte:
        log.info("Resultado: descartada. Motivo: %s", "; ".join(situacao.descarte))
    elif situacao.alertas:
        log.info("Resultado: na lista, para conferir: %s", "; ".join(situacao.alertas))
    else:
        log.info("Resultado: passou nos filtros e está na lista com o status 'novo'.")
    log.info("Lista de vagas (abre no Excel): %s", armazem.arquivo_da_lista)
    return SAIDA_OK


def _geral(_: argparse.Namespace, repo: RepositorioPessoasArquivos) -> int:
    pessoa, perfil = _pessoa_com_perfil(repo)
    cargos = cargos_desejados(perfil)
    dados = candidatura.preparar_geral(repo, pessoa, cargos, date.today())
    log.info("Currículo geral preparado: pessoas/%s/candidaturas/%s/", pessoa.id, dados.pasta)
    log.info("  com tudo o que está no currículo base e nas respostas, sem vaga.")
    log.info("Próximo passo: o redator (IA) escreve o texto; depois python jf.py conferir geral e docx geral")
    return SAIDA_OK


def _preparar(args: argparse.Namespace, repo: RepositorioPessoasArquivos) -> int:
    pessoa, perfil = _pessoa_com_perfil(repo)
    armazem = _armazem(pessoa.pasta / "vagas")
    respondidos = setup.ler_respondidos(repo, pessoa)
    notas = filtro.notas_atuais(
        armazem, perfil, date.today(), municipios=carregar_municipios(), respondidos=respondidos
    )
    prontas = candidatura.vagas_para_candidatura(repo, pessoa, notas)
    alvos = [v.codigo for v in prontas] if args.boas else args.vagas
    if not alvos:
        if not prontas:
            log.info(
                "Nenhuma vaga com nota acima de 60. Rode /triar (ou python jf.py nota) e responda "
                "as perguntas."
            )
            return SAIDA_OK
        log.info("Vagas boas, nota acima de 60 (escolha pelo código: python jf.py preparar <código>):")
        for v in prontas:
            empresa = f" ({v.nota.vaga.empresa})" if v.nota.vaga.empresa else ""
            pronta = f"  [já preparada: candidaturas/{v.pasta}/]" if v.pasta else ""
            log.info("  %3s  %s  %s%s%s", v.nota.valor, v.codigo, v.nota.vaga.titulo, empresa, pronta)
        return SAIDA_OK
    for alvo in alvos:
        dados = candidatura.preparar(
            repo,
            pessoa,
            armazem,
            notas,
            perfil=perfil,
            respondidos=respondidos,
            alvo=alvo,
            hoje=date.today(),
            forcar=args.forcar,
        )
        log.info("Candidatura preparada: pessoas/%s/candidaturas/%s/", pessoa.id, dados.pasta)
        log.info(
            "  %s (%s), nota %s",
            dados.vaga.titulo,
            dados.vaga.empresa or "empresa não informada",
            dados.nota or "-",
        )
        if candidatura.tem_textos(repo, pessoa, dados.pasta):
            log.info(
                "  os textos do redator continuam; confira de novo: python jf.py conferir %s", dados.codigo
            )
    log.info("Próximo passo: python jf.py guia")
    return SAIDA_OK


def _conferir(args: argparse.Namespace, repo: RepositorioPessoasArquivos) -> int:
    pessoa = _pessoa_ativa(repo)
    with CorretorLanguageTool() as corretor:
        pasta, c = candidatura.conferir(repo, pessoa, args.vaga, corretor, date.today())
    log.info("Conferência gravada: pessoas/%s/candidaturas/%s/conferencia.md", pessoa.id, pasta)
    log.info("Situação: %s", c.situacao.upper())
    if c.corrigidos:
        log.info("  O script corrigiu acentos: %s", ", ".join(c.corrigidos))
    for motivo in c.reprovacoes:
        log.info("  REPROVA: %s", motivo)
    for achado in c.do_tipo("confirmar"):
        log.info('  CONFIRMAR com a pessoa: "%s" (%s)', achado.item, achado.onde)
    if c.portugues_erro:
        log.warning("  Atenção: a correção de português não rodou: %s", c.portugues_erro)
    return SAIDA_OK if c.situacao == "aprovado" else SAIDA_ERRO


def _confirmar(args: argparse.Namespace, repo: RepositorioPessoasArquivos) -> int:
    pessoa = _pessoa_ativa(repo)
    sim = _sim_ou_nao(args.resposta)
    tirados = candidatura.confirmar(
        repo,
        pessoa,
        args.dado,
        sim=sim,
        detalhes=" ".join(args.detalhes),
        hoje=date.today(),
        vaga=args.vaga or "",
    )
    if sim:
        log.info('Gravado em entrada/respostas.md: "%s" confirmado pela pessoa.', args.dado)
    else:
        log.info('Gravado em entrada/respostas.md: "%s" NÃO confirmado.', args.dado)
        if tirados:
            log.info("  O script tirou o dado de %d item(ns) de lista do curriculo.md.", tirados)
    log.info("Depois: python jf.py conferir <código>")
    return SAIDA_OK


def _docx(args: argparse.Namespace, repo: RepositorioPessoasArquivos) -> int:
    pessoa = _pessoa_ativa(repo)
    relativo, avisos = candidatura.gerar_docx(repo, pessoa, args.vaga, gravar_curriculo_docx)
    log.info("Currículo gerado: pessoas/%s/%s", pessoa.id, relativo)
    for aviso in avisos:
        log.warning("  Atenção: %s", aviso)
    log.info("Confira o arquivo no Word antes de enviar. O envio é sempre feito pela própria pessoa.")
    return SAIDA_OK


def _conferir_base(_: argparse.Namespace, repo: RepositorioPessoasArquivos) -> int:
    pessoa = _pessoa_ativa(repo)
    resultado = setup.conferir_base(repo, pessoa, date.today())
    log.info("Conferência gravada: pessoas/%s/%s", pessoa.id, setup.CONFERENCIA_BASE)
    for achado in resultado.do_tipo("negado"):
        log.info('  A PESSOA DISSE QUE NÃO TEM: "%s"', achado.item)
    for achado in resultado.do_tipo("confirmar"):
        log.info('  SEM ORIGEM: "%s" (linha: %s)', achado.item, achado.linha)
    if not resultado.do_tipo("negado") and not resultado.do_tipo("confirmar"):
        log.info("  Tudo o que o currículo base diz tem origem.")
        return SAIDA_OK
    return SAIDA_ERRO


def _enviada(args: argparse.Namespace, repo: RepositorioPessoasArquivos) -> int:
    pessoa = _pessoa_ativa(repo)
    c = acompanhamento.marcar_enviada(repo, pessoa, args.vaga, args.data or "", date.today())
    log.info(
        "Registrado: candidatura para %s (%s) enviada em %s.", c.cargo, c.empresa, c.acompanhamento.enviada_em
    )
    return SAIDA_OK


def _retorno(args: argparse.Namespace, repo: RepositorioPessoasArquivos) -> int:
    pessoa = _pessoa_ativa(repo)
    c = acompanhamento.registrar_retorno(repo, pessoa, args.vaga, " ".join(args.resposta), date.today())
    log.info("Registrado: %s (%s) respondeu: %s", c.empresa, c.cargo, c.acompanhamento.retorno)
    return SAIDA_OK


def _pendentes(args: argparse.Namespace, repo: RepositorioPessoasArquivos) -> int:
    pessoa = _pessoa_ativa(repo)
    hoje = date.today()
    todas, atrasadas = acompanhamento.acompanhar(repo, pessoa, hoje, args.dias)
    log.info("Acompanhamento atualizado: pessoas/%s/%s", pessoa.id, acompanhamento.ACOMPANHAMENTO_MD)
    faltam = [c for c in todas if not c.acompanhamento.enviada_em]
    if faltam:
        log.info("Preparadas e ainda não enviadas (%d):", len(faltam))
        for c in faltam:
            log.info("  %s: %s (%s)", c.codigo, c.cargo, c.empresa)
    if not atrasadas:
        log.info("Nenhuma candidatura sem resposta há mais de %d dias.", args.dias)
        return SAIDA_OK
    log.info("Sem resposta há mais de %d dias (%d):", args.dias, len(atrasadas))
    for c in atrasadas:
        log.info(
            "  %s: %s (%s), enviada em %s -> %s",
            c.codigo,
            c.cargo,
            c.empresa,
            c.acompanhamento.enviada_em,
            c.proximo_passo(hoje, args.dias),
        )
    return SAIDA_OK


def _followup(args: argparse.Namespace, repo: RepositorioPessoasArquivos) -> int:
    pessoa = _pessoa_ativa(repo)
    relativo = acompanhamento.gerar_followup(repo, pessoa, args.vaga, date.today())
    log.info("Rascunho de follow-up: pessoas/%s/%s", pessoa.id, relativo)
    log.info("A pessoa revisa e envia sozinha. O sistema nunca envia mensagens.")
    return SAIDA_OK


def _situacao_da_pessoa(repo: RepositorioPessoasArquivos, pessoa: Pessoa) -> tuple[Situacao, Pendencias]:
    """O que falta para a pessoa, sem gravar nada (o filtro e as notas são calculados em memória)."""
    perfil = repo.ler_perfil(pessoa)
    resultado = None
    if perfil is not None and repo.existe(pessoa, "vagas/vagas.csv"):
        resultado = filtro.avaliar_sem_gravar(
            _armazem(pessoa.pasta / "vagas"),
            perfil,
            date.today(),
            municipios=carregar_municipios(),
            respondidos=setup.ler_respondidos(repo, pessoa),
        )
    return guia.levantar(repo, pessoa, resultado, date.today())


def _guia(_: argparse.Namespace, repo: RepositorioPessoasArquivos) -> int:
    pessoa = _pessoa_ativa(repo)
    situacao, pendencias = _situacao_da_pessoa(repo, pessoa)
    passos = proximos_passos(situacao, pendencias)
    if not passos:
        log.info("Nada pendente. Para procurar vagas novas: python jf.py buscar")
        return SAIDA_OK
    if pendencias.total():
        log.info("Perguntas esperando a sua resposta: %d (python jf.py perguntas)", pendencias.total())
    for i, passo in enumerate(passos):
        titulo = "Próximo passo" if i == 0 else "Depois"
        log.info("%s [%s]: %s", titulo, QUEM_TEXTO[passo.quem], passo.texto)
        if passo.comando:
            log.info("    %s", passo.comando)
    return SAIDA_OK


def _perguntas(_: argparse.Namespace, repo: RepositorioPessoasArquivos) -> int:
    pessoa = _pessoa_ativa(repo)
    pendencias = _situacao_da_pessoa(repo, pessoa)[1]
    if not pendencias.total():
        log.info("Nenhuma pergunta pendente. Para ver o próximo passo: python jf.py guia")
        return SAIDA_OK
    log.info(
        "%d pergunta(s). Responda com as suas palavras; Enter pula. Cada resposta é gravada na hora "
        "(Ctrl+C para parar).",
        pendencias.total(),
    )
    feito = guia.fazer_perguntas(
        repo, pessoa, pendencias=pendencias, ler=input, avisar=log.info, hoje=date.today()
    )
    log.info("\n%d resposta(s) gravada(s) em entrada/respostas.md.", feito.total())
    if feito.interrompido:
        log.info("Parou antes do fim: rode python jf.py perguntas de novo para continuar.")
    if feito.requisitos:
        resultado, armazem = _filtrar_da_pessoa(repo, pessoa, repo.ler_perfil(pessoa) or {})
        _mostrar_notas(resultado)
        log.info("Lista de vagas atualizada: %s", armazem.arquivo_da_lista)
    for codigo in sorted(feito.candidaturas):
        log.info("Confira de novo o texto da vaga: python jf.py conferir %s", codigo)
    if feito.perfilador or feito.lacunas or feito.base:
        log.info("O perfilador usa as respostas no próximo /setup (no Claude Code).")
    log.info("Para ver o próximo passo: python jf.py guia")
    return SAIDA_OK


def _sim_ou_nao(texto: str) -> bool:
    resposta = {"sim": True, "s": True, "nao": False, "não": False, "n": False}.get(texto.lower())
    if resposta is None:
        raise EntradaInvalida("A resposta deve ser 'sim' ou 'nao'.")
    return resposta


Comando = Callable[[argparse.Namespace, RepositorioPessoasArquivos], int]


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="jf", description="JobFinder: busca de emprego assistida.")
    p.add_argument(
        "--debug", action="store_true", help="mostra detalhes técnicos (para quem mantém o sistema)"
    )
    p.add_argument(
        "--versao",
        action="version",
        version=f"JobFinder {versao()}",
        help="mostra a versão (a data em que saiu)",
    )
    sub = p.add_subparsers(dest="comando", required=True)

    def comando(nome: str, funcao: Comando, ajuda: str) -> argparse.ArgumentParser:
        s = sub.add_parser(nome, help=ajuda)
        s.set_defaults(funcao=funcao)
        return s

    comando("novo", _novo, "cadastra uma pessoa e a deixa ativa").add_argument("nome", nargs="+")
    comando("lista", _lista, "mostra as pessoas e a etapa de cada uma")
    comando("guia", _guia, "mostra o que falta fazer e o próximo passo")
    comando("perguntas", _perguntas, "faz no terminal as perguntas pendentes")
    comando("usar", _usar, "escolhe a pessoa ativa").add_argument("termo", nargs="+")
    comando("ativa", _ativa, "mostra a pessoa ativa")
    comando("curriculo", _curriculo, "encontra o currículo e converte DOCX e PDF para texto")
    f = comando("formulario", _formulario, "gera o formulário fixo do setup")
    f.add_argument("--refazer", action="store_true", help="gera de novo, apagando as respostas")
    comando("preferencias", _preferencias, "grava a parte fixa do perfil.yml a partir do formulário")
    comando("validar", _validar, "confere o perfil.yml")
    comando("resumo", _resumo, "mostra o perfil em linguagem simples")
    b = comando("buscar", _buscar, "busca vagas nas plataformas que não proíbem robôs")
    b.add_argument("fontes", nargs="*", help="gupy, 99jobs, ciee, ciadetalentos (padrão: todas)")
    b.add_argument("--teste", help="cargo para uma busca de teste, sem pessoa ativa")
    b.add_argument("--saida", help="pasta de saída da busca de teste")
    comando("filtrar", _filtrar, "aplica de novo os filtros às vagas guardadas")
    comando("link", _link, "lê a página de uma vaga achada pela pessoa").add_argument("endereco")
    t = comando("triar", _triar, "abre com robô a página das vagas sem texto e prepara as que a IA não leu")
    t.add_argument("--sem-internet", action="store_true", help="não abre páginas; só prepara a leitura")
    comando("nota", _nota, "soma a nota (0 a 100) das vagas lidas e agrupa as perguntas")
    r = comando("responder", _responder, "grava a resposta da pessoa sobre um requisito")
    r.add_argument("requisito")
    r.add_argument("resposta", help="sim ou nao")
    r.add_argument("detalhes", nargs="*", help="onde e quando aprendeu ou usou")
    pr = comando("preparar", _preparar, "cria a pasta da candidatura de uma vaga boa (nota acima de 60)")
    pr.add_argument("vagas", nargs="*", help="código da vaga (sem nada: mostra as vagas boas)")
    pr.add_argument("--boas", action="store_true", help="prepara todas as vagas com nota acima de 60")
    pr.add_argument("--forcar", action="store_true", help="aceita vaga com nota de 60 ou menos")
    comando("geral", _geral, "prepara o currículo geral (com tudo, sem vaga) em candidaturas/geral/")
    comando("conferir", _conferir, "confere o currículo e a mensagem de uma candidatura").add_argument("vaga")
    c = comando("confirmar", _confirmar, "grava a resposta da pessoa sobre um dado sem origem")
    c.add_argument("dado")
    c.add_argument("resposta", help="sim ou nao")
    c.add_argument("detalhes", nargs="*", help="onde e quando")
    c.add_argument("--vaga", help="código da vaga em que o dado apareceu")
    comando("docx", _docx, "gera o curriculo.docx de uma candidatura").add_argument("vaga")
    comando("conferir-base", _conferir_base, "confere o curriculo-base.md com a trava contra invenção")
    _comandos_do_acompanhamento(comando)
    return p


def _comandos_do_acompanhamento(comando: Callable[[str, Comando, str], argparse.ArgumentParser]) -> None:
    e = comando("enviada", _enviada, "registra que a pessoa enviou a candidatura")
    e.add_argument("vaga")
    e.add_argument("data", nargs="?", help="AAAA-MM-DD (padrão: hoje)")
    rt = comando("retorno", _retorno, "registra o que a empresa respondeu")
    rt.add_argument("vaga")
    rt.add_argument("resposta", nargs="+")
    pe = comando("pendentes", _pendentes, "candidaturas sem resposta e acompanhamento.md")
    pe.add_argument("--dias", type=int, default=DIAS_PARA_FOLLOWUP, help="dias sem resposta (padrão: 7)")
    comando("followup", _followup, "rascunho de follow-up por modelo, sem IA").add_argument("vaga")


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
