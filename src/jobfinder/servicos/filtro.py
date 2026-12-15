"""Casos de uso da fase 2 depois da busca: completar vagas da 99jobs, filtrar e receber link colado."""

import logging
from collections import Counter
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any
from urllib.parse import urlsplit

from jobfinder.contratos import ArmazemDeVagas, LeitorDePagina
from jobfinder.dominio.erros import BloqueioDoSite, ErroDaFonte
from jobfinder.dominio.filtros import Avaliacao, avaliar, criterios_de, separar_repetidas
from jobfinder.dominio.lista_vagas import linhas_descartadas, montar_lista
from jobfinder.dominio.municipios import SEM_MUNICIPIOS, Municipios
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

    def contar(self, situacao: str) -> int:
        return sum(1 for a in self.avaliacoes if a.situacao == situacao)


def categoria(motivo: str) -> str:
    """Resumo do motivo de descarte, para mostrar quantas vagas saíram por cada razão."""
    grupos = (
        ("inscrições encerradas", "encerrada ou publicada há mais de 30 dias"),
        ("publicada há mais", "encerrada ou publicada há mais de 30 dias"),
        ("cargo que a pessoa", "cargo que a pessoa não quer"),
        ("tem a palavra", "palavra eliminatória"),
        ("sinal de golpe", "sinal de golpe"),
        ("salário", "salário abaixo do mínimo"),
        ("contrato", "tipo de contrato"),
        ("modalidade", "modalidade (remoto, híbrido, presencial)"),
    )
    texto = motivo.lower()
    return next((nome for comeco, nome in grupos if texto.startswith(comeco)), "cidade fora das aceitas")


def _para_candidatas(av: Avaliacao) -> dict[str, Any]:
    return {**av.vaga.para_dict(), "situacao": av.situacao, "alertas": list(av.alertas)}


def filtrar(
    armazem: ArmazemDeVagas,
    perfil: Mapping[str, Any],
    hoje: date,
    agora: Callable[[], datetime],
    municipios: Municipios = SEM_MUNICIPIOS,
) -> ResultadoFiltro:
    """Aplica os filtros objetivos a todas as vagas guardadas e grava candidatas.json,
    descartadas.csv e vagas.csv (preservando o que a pessoa escreveu)."""
    criterios = criterios_de(perfil, municipios)
    detalhes = armazem.ler_detalhes()
    vagas = [completar(v, detalhes[v.id]) if v.id in detalhes else v for v in armazem.todas_as_vagas()]
    unicas, repetidas = separar_repetidas(vagas)
    avaliacoes = [avaliar(v, criterios, hoje) for v in unicas]

    armazem.gravar_descartadas(linhas_descartadas(avaliacoes, repetidas))
    linhas, novas = montar_lista(armazem.ler_lista(), avaliacoes, hoje)
    armazem.gravar_lista(linhas)
    armazem.gravar_candidatas([_para_candidatas(a) for a in avaliacoes if not a.descarte], agora())

    resultado = ResultadoFiltro(avaliacoes, len(repetidas), novas)
    for av in avaliacoes:
        resultado.motivos.update({categoria(m) for m in av.descarte})
    return resultado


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
