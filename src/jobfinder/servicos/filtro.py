"""Casos de uso da fase 2 depois da busca: completar vagas da 99jobs, filtrar e receber link colado."""

import logging
from collections import Counter
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from typing import Any
from urllib.parse import urlsplit

from jobfinder.contratos import ArmazemDeVagas, LeitorDePagina
from jobfinder.dominio.erros import BloqueioDoSite, EntradaInvalida, ErroDaFonte
from jobfinder.dominio.filtros import (
    DIAS_MAXIMOS,
    Avaliacao,
    avaliar,
    criterios_de,
    republicadas,
    separar_repetidas,
)
from jobfinder.dominio.lista_vagas import descartada_pela_pessoa, linhas_descartadas, montar_lista
from jobfinder.dominio.municipios import SEM_MUNICIPIOS, Municipios
from jobfinder.dominio.nota import (
    Nota,
    Saberes,
    calcular_nota,
    ler_avaliacao,
    nome_do_arquivo,
    saberes_de,
    texto_das_perguntas,
    texto_para_leitura,
)
from jobfinder.dominio.vaga import Vaga, acumular, completar, conferir_link

log = logging.getLogger(__name__)

FONTE_LINK = "link"
# Só as vagas no próprio 99jobs.com têm os dados na página; as dos subdomínios de empresas
# (ex.: vagasempresa.99jobs.com) montam a página por endereços internos, que o robô não usa.
HOSTS_99JOBS_COM_DADOS = frozenset({"99jobs.com", "www.99jobs.com"})
LIMITE_DE_PAGINAS_99JOBS = 20


# ---- filtrar ----------------------------------------------------------------------------------------


@dataclass(slots=True)
class ResultadoFiltro:
    avaliacoes: list[Avaliacao]
    repetidas: int
    novas_na_lista: int
    motivos: Counter[str] = field(default_factory=Counter)
    notas: list[Nota] = field(default_factory=list)  # vagas lidas pela IA
    sem_leitura: list[Vaga] = field(default_factory=list)  # passaram no filtro, falta a IA ler
    sem_descricao: int = 0  # passaram no filtro, mas não há texto para a IA ler
    problemas: list[str] = field(default_factory=list)  # avaliações da IA com erro (ignoradas)

    def contar(self, situacao: str) -> int:
        return sum(1 for a in self.avaliacoes if a.situacao == situacao)

    def faixas(self) -> Counter[str]:
        """Quantas vagas com nota são boas (acima de 60) e quantas não."""
        return Counter("boas" if n.boa else "abaixo" for n in self.notas if n.valor is not None)

    def perguntar(self) -> int:
        return sum(1 for n in self.notas if n.status == "perguntar")


_ANTIGA = f"encerrada ou publicada há mais de {DIAS_MAXIMOS} dias"


def categoria(motivo: str) -> str:
    """Resumo do motivo de descarte, para mostrar quantas vagas saíram por cada razão."""
    grupos = (
        ("inscrições encerradas", _ANTIGA),
        ("publicada há mais", _ANTIGA),
        ("cargo que a pessoa", "cargo que a pessoa não quer"),
        ("tem a palavra", "palavra eliminatória"),
        ("sinal de golpe", "sinal de golpe"),
        ("salário", "salário abaixo do mínimo"),
        ("contrato", "tipo de contrato"),
        ("modalidade", "modalidade (remoto, híbrido, presencial)"),
        ("pede ", "exigência lida no texto (escolaridade ou idioma)"),
        ("nível", "nível da vaga"),
    )
    texto = motivo.lower()
    return next((nome for comeco, nome in grupos if texto.startswith(comeco)), "cidade fora das aceitas")


def _para_candidatas(av: Avaliacao) -> dict[str, Any]:
    return {**av.vaga.para_dict(), "situacao": av.situacao, "alertas": list(av.alertas)}


def _aplicar_notas(
    avaliacoes: list[Avaliacao],
    armazem: ArmazemDeVagas,
    perfil: Mapping[str, Any],
    saberes: Saberes,
) -> tuple[list[Avaliacao], ResultadoFiltro]:
    """Junta a leitura da IA (avaliacao/<vaga>.json) a cada vaga que passou no filtro."""
    lidas = armazem.ler_avaliacoes()
    parcial = ResultadoFiltro([], 0, 0)
    saida: list[Avaliacao] = []
    for av in avaliacoes:
        nome = nome_do_arquivo(av.vaga.id)
        if av.descarte or nome not in lidas:
            if not av.descarte:
                if av.vaga.descricao:
                    parcial.sem_leitura.append(av.vaga)
                else:
                    parcial.sem_descricao += 1
            saida.append(av)
            continue
        try:
            ia = ler_avaliacao(lidas[nome], f"avaliacao/{nome}.json")
            if ia.vaga != av.vaga.id:
                raise EntradaInvalida(f"avaliacao/{nome}.json: é da vaga {ia.vaga!r}, não de {av.vaga.id!r}")
        except EntradaInvalida as e:
            parcial.problemas.append(str(e))
            saida.append(av)
            continue
        nota = calcular_nota(av, ia, perfil, saberes)
        parcial.notas.append(nota)
        saida.append(replace(av, descarte=nota.descarte, alertas=nota.alertas))
    return saida, parcial


def _avaliar_tudo(
    armazem: ArmazemDeVagas,
    perfil: Mapping[str, Any],
    hoje: date,
    municipios: Municipios,
    respondidos: Mapping[str, Any],
) -> tuple[list[Avaliacao], list[tuple[Vaga, Vaga]], ResultadoFiltro]:
    criterios = criterios_de(perfil, municipios)
    detalhes = armazem.ler_detalhes()
    vagas = [completar(v, detalhes[v.id]) if v.id in detalhes else v for v in armazem.todas_as_vagas()]
    unicas, repetidas = separar_repetidas(vagas)
    de_novo = republicadas(repetidas)
    avaliadas = [avaliar(v, criterios, hoje) for v in unicas]
    avaliadas = [
        replace(av, alertas=(*av.alertas, de_novo[av.vaga.id])) if av.vaga.id in de_novo else av
        for av in avaliadas
    ]
    avaliacoes, resultado = _aplicar_notas(avaliadas, armazem, perfil, saberes_de(perfil, respondidos))
    tiradas = {linha.link for linha in armazem.ler_lista() if descartada_pela_pessoa(linha.status)}
    resultado.notas = [n for n in resultado.notas if n.vaga.link not in tiradas]
    return avaliacoes, repetidas, resultado


def notas_atuais(
    armazem: ArmazemDeVagas,
    perfil: Mapping[str, Any],
    hoje: date,
    *,
    municipios: Municipios = SEM_MUNICIPIOS,
    respondidos: Mapping[str, Any] | None = None,
) -> list[Nota]:
    """As notas das vagas lidas pela IA, calculadas como no `filtrar`, mas sem gravar nada."""
    return _avaliar_tudo(armazem, perfil, hoje, municipios, respondidos or {})[2].notas


def avaliar_sem_gravar(
    armazem: ArmazemDeVagas,
    perfil: Mapping[str, Any],
    hoje: date,
    *,
    municipios: Municipios = SEM_MUNICIPIOS,
    respondidos: Mapping[str, Any] | None = None,
) -> ResultadoFiltro:
    """Filtro e notas como no `filtrar` (notas, vagas que falta a IA ler), sem gravar nada (para o guia)."""
    return _avaliar_tudo(armazem, perfil, hoje, municipios, respondidos or {})[2]


def filtrar(
    armazem: ArmazemDeVagas,
    perfil: Mapping[str, Any],
    hoje: date,
    agora: Callable[[], datetime],
    *,
    municipios: Municipios = SEM_MUNICIPIOS,
    respondidos: Mapping[str, Any] | None = None,
) -> ResultadoFiltro:
    """Aplica os filtros objetivos a todas as vagas guardadas e, nas que a IA já leu, a nota (0 a 100).
    Grava candidatas.json, descartadas.csv, perguntas.md e vagas.csv (preservando o que a pessoa
    escreveu). ``respondidos`` é o conteúdo de entrada/requisitos.yml."""
    avaliacoes, repetidas, resultado = _avaliar_tudo(armazem, perfil, hoje, municipios, respondidos or {})
    notas = {
        n.vaga.link: ("" if n.valor is None else str(n.valor), n.status)
        for n in resultado.notas
        if not n.descarte
    }

    armazem.gravar_descartadas(linhas_descartadas(avaliacoes, repetidas))
    linhas, novas = montar_lista(armazem.ler_lista(), avaliacoes, hoje, notas)
    armazem.gravar_lista(linhas)
    armazem.gravar_candidatas([_para_candidatas(a) for a in avaliacoes if not a.descarte], agora())
    armazem.gravar_perguntas(
        texto_das_perguntas(resultado.notas, hoje.isoformat())
        or f"# Perguntas sobre as vagas ({hoje.isoformat()})\n\nNenhuma pergunta pendente.\n"
    )

    resultado.avaliacoes, resultado.repetidas, resultado.novas_na_lista = avaliacoes, len(repetidas), novas
    for av in avaliacoes:
        resultado.motivos.update({categoria(m) for m in av.descarte})
    return resultado


def preparar_leitura(armazem: ArmazemDeVagas, resultado: ResultadoFiltro) -> list[str]:
    """Grava avaliacao/entrada/<vaga>.md para cada vaga que falta a IA ler. Devolve os nomes."""
    textos = {
        nome_do_arquivo(v.id): texto_para_leitura(v, f"vagas/avaliacao/{nome_do_arquivo(v.id)}.json")
        for v in resultado.sem_leitura
    }
    armazem.gravar_para_leitura(textos)
    return sorted(textos)


# ---- completar as vagas da 99jobs -------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class ResultadoComplemento:
    lidas: int = 0  # páginas com os dados da vaga
    sem_dados: int = 0  # páginas abertas, mas sem os dados
    faltaram: int = 0  # ficaram para a próxima rodada (limite por rodada)
    problema: str | None = None


def _precisa_abrir(vaga: Vaga, ja_lidas: Mapping[str, object]) -> bool:
    return (
        not vaga.descricao
        and vaga.id not in ja_lidas
        and (urlsplit(vaga.link).hostname or "") in HOSTS_99JOBS_COM_DADOS
    )


def completar_99jobs(
    armazem: ArmazemDeVagas,
    ler_pagina: LeitorDePagina,
    perfil: Mapping[str, Any],
    hoje: date,
    *,
    limite: int = LIMITE_DE_PAGINAS_99JOBS,
    municipios: Municipios = SEM_MUNICIPIOS,
) -> ResultadoComplemento:
    """Abre a página das vagas da 99jobs que ainda não têm descrição, só das que já passaram nos
    filtros que não precisam de texto, no máximo ``limite`` por rodada. Cada página é lida uma vez."""
    criterios = criterios_de(perfil, municipios)
    detalhes = armazem.ler_detalhes()
    pendentes = [
        v
        for v in armazem.vagas_da_fonte("99jobs")
        if _precisa_abrir(v, detalhes) and not avaliar(v, criterios, hoje).descarte
    ]
    lidas = sem_dados = 0
    problema = None
    for vaga in pendentes[:limite]:
        try:
            pagina = ler_pagina(vaga.link)
        except BloqueioDoSite as e:
            problema = f"parei: {e}"
            break
        except ErroDaFonte as e:
            log.warning("Não consegui ler %s: %s", vaga.link, e)
            continue
        detalhes[vaga.id] = pagina.como_detalhe(hoje.isoformat())
        lidas, sem_dados = (lidas + 1, sem_dados) if pagina.estruturado else (lidas, sem_dados + 1)
    armazem.gravar_detalhes(detalhes)
    faltaram = max(0, len(pendentes) - lidas - sem_dados)
    return ResultadoComplemento(lidas, sem_dados, faltaram, problema)


# ---- link colado ------------------------------------------------------------------------------------


def colar_link(
    armazem: ArmazemDeVagas, ler_pagina: LeitorDePagina, texto: str, agora: Callable[[], datetime]
) -> tuple[Vaga, bool]:
    """Lê a página de uma vaga que a pessoa achou navegando e guarda junto com as outras.
    Devolve (vaga, a página tinha os dados organizados da vaga)."""
    url = conferir_link(texto)
    pagina = ler_pagina(url)
    quando = agora()
    vaga = Vaga(
        id=f"{FONTE_LINK}:{url}",
        fonte=FONTE_LINK,
        titulo=pagina.titulo or url,
        empresa=pagina.empresa,
        link=url,
        pagina_busca=url,
        cidade=pagina.cidade,
        estado=pagina.estado,
        modalidade=pagina.modalidade,
        contrato=pagina.contrato,
        publicada_em=pagina.publicada_em,
        prazo=pagina.prazo,
        salario=pagina.salario,
        descricao=pagina.descricao,
        termos=["link colado"],
        coletada_em=quando.isoformat(timespec="seconds"),
    )
    historico = acumular(armazem.vagas_da_fonte(FONTE_LINK), [vaga], quando.date())
    armazem.gravar_bruto(FONTE_LINK, ["link colado"], historico, quando)
    return vaga, pagina.estruturado
