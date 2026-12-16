"""Caso de uso: rodada de busca de vagas (seção 6 do plano) e atualização de vagas.csv."""

import logging
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from jobfinder.contratos import ArmazemDeVagas, FonteDeVagas, Navegador
from jobfinder.dominio.controle import EstadoFonte, motivo_para_pular
from jobfinder.dominio.erros import BloqueioDoSite, ErroDaFonte, ProibidoPeloRobots
from jobfinder.dominio.filtros import DIAS_MAXIMOS, Recorte, juntar_recortes
from jobfinder.dominio.lista_vagas import mesclar
from jobfinder.dominio.vaga import Vaga, acumular

log = logging.getLogger(__name__)


@dataclass(slots=True)
class ResultadoFonte:
    fonte: str
    vagas: int = 0
    termos_ok: int = 0
    termos_total: int = 0
    pulada: str | None = None
    problema: str | None = None

    def descrever(self) -> str:
        if self.pulada:
            return self.pulada
        texto = f"{self.vagas} vagas ({self.termos_ok} de {self.termos_total} termos)"
        return texto + (f"; parou: {self.problema}" if self.problema else "")


def pagina_antiga(lista: Sequence[Vaga], limite: str) -> bool:
    """Metade ou mais das vagas da página foi publicada antes de ``limite`` (data ISO)? A Gupy mostra
    as mais novas primeiro, então as páginas seguintes seriam ainda mais antigas e iriam para o descarte.
    Página sem datas (99jobs) nunca conta como antiga."""
    antigas = sum(1 for v in lista if v.publicada_em and v.publicada_em < limite)
    return bool(lista) and antigas * 2 >= len(lista)


def _paginas_do_termo(
    fonte: FonteDeVagas,
    navegador: Navegador,
    termo: str,
    *,
    recorte: Recorte,
    paginas: int,
    limite: str = "",
) -> list[Vaga]:
    """Lê até ``paginas`` páginas do termo. Para antes se uma página não traz vaga nova, vem menor
    que a primeira (era a última) ou já é de vagas antigas, para não pedir ao site páginas inúteis."""
    vistas: dict[str, Vaga] = {}
    tamanho = 0
    for pagina in range(1, paginas + 1):
        lista = fonte.buscar(navegador, termo, recorte, pagina)
        tamanho = tamanho or len(lista)
        novas = [v for v in lista if v.id not in vistas]
        vistas.update((v.id, v) for v in novas)
        if not novas or len(lista) < tamanho or (limite and pagina_antiga(lista, limite)):
            break
    return list(vistas.values())


def paginas_por_recorte(paginas: int, recortes: int) -> list[int]:
    """Divide as páginas de um termo entre os recortes (regra: até ``paginas`` por termo). Cada recorte
    recebe pelo menos uma página; a sobra vai para os primeiros (a busca remota vem primeiro)."""
    if recortes <= 0:
        return []
    base, sobra = divmod(paginas, recortes)
    return [max(1, base + (1 if i < sobra else 0)) for i in range(recortes)]


def _buscar_na_fonte(
    fonte: FonteDeVagas,
    navegador: Navegador,
    termos: Sequence[str],
    *,
    estado: EstadoFonte,
    hoje: date,
    agora: Callable[[], datetime],
    recortes: Sequence[Recorte],
    paginas: int,
) -> tuple[dict[str, Vaga], list[str], str | None]:
    coletadas: dict[str, Vaga] = {}
    termos_ok: list[str] = []
    for termo in termos:
        log.info("  %s: buscando '%s'...", fonte.nome, termo)
        try:
            vagas = [
                vaga
                for recorte, maximo in zip(recortes, paginas_por_recorte(paginas, len(recortes)), strict=True)
                for vaga in _paginas_do_termo(
                    fonte,
                    navegador,
                    termo,
                    recorte=recorte,
                    paginas=maximo,
                    limite=(hoje - timedelta(days=DIAS_MAXIMOS)).isoformat(),
                )
            ]
        except BloqueioDoSite as e:
            estado.bloqueada_em, estado.motivo = hoje.isoformat(), str(e)
            return coletadas, termos_ok, f"bloqueada: {e}"
        except ProibidoPeloRobots as e:
            estado.desligada, estado.motivo = hoje.isoformat(), str(e)
            return coletadas, termos_ok, f"desligada: {e}"
        except ErroDaFonte as e:
            return coletadas, termos_ok, f"erro: {e}"
        quando = agora().isoformat(timespec="seconds")
        for v in vagas:
            if v.id in coletadas:
                if termo not in coletadas[v.id].termos:
                    coletadas[v.id].termos.append(termo)
            else:
                v.termos, v.coletada_em = [termo], quando
                coletadas[v.id] = v
        termos_ok.append(termo)
    return coletadas, termos_ok, None


def rodar_busca(
    fontes: Mapping[str, FonteDeVagas],
    criar_navegador: Callable[[], Navegador],
    armazem: ArmazemDeVagas,
    termos: Sequence[str],
    *,
    hoje: date,
    agora: Callable[[], datetime] = datetime.now,
    limite_diario: bool = True,
    recortes: Sequence[Recorte] = (Recorte(),),
    paginas: int = 1,
) -> list[ResultadoFonte]:
    """Roda cada fonte, respeitando bloqueios, o robots.txt e (se ``limite_diario``) uma rodada por dia.

    ``recortes``: as buscas de cada termo, com os filtros do próprio site (modalidade e estado; ver
    ``recortes_da_busca``). Site que não filtra por estado recebe um recorte só, sem estado.
    ``paginas``: quantas páginas ler por termo, no máximo, divididas entre os recortes (cada recorte
    lê pelo menos uma)."""
    termos = [t.strip() for t in termos if t.strip()]
    controle = armazem.ler_controle()
    resultados: list[ResultadoFonte] = []
    for nome, fonte in fontes.items():
        estado = controle.setdefault(nome, EstadoFonte())
        motivo = motivo_para_pular(estado, hoje, limite_diario=limite_diario)
        if motivo:
            resultados.append(ResultadoFonte(nome, pulada=motivo))
            continue
        coletadas, termos_ok, problema = _buscar_na_fonte(
            fonte,
            criar_navegador(),
            termos,
            estado=estado,
            hoje=hoje,
            agora=agora,
            recortes=recortes if fonte.filtra_estado else (juntar_recortes(recortes),),
            paginas=paginas,
        )
        if termos_ok:
            estado.ultima_rodada = hoje.isoformat()
            historico = acumular(armazem.vagas_da_fonte(nome), coletadas.values(), hoje)
            armazem.gravar_bruto(nome, termos_ok, historico, agora())
        resultados.append(
            ResultadoFonte(nome, len(coletadas), len(termos_ok), len(termos), problema=problema)
        )
    armazem.gravar_controle(controle)
    return resultados


def atualizar_lista(armazem: ArmazemDeVagas, hoje: date) -> tuple[int, int]:
    """Junta as vagas brutas de todas as fontes em vagas.csv. Devolve (total, novas)."""
    linhas, novas = mesclar(armazem.ler_lista(), armazem.todas_as_vagas(), hoje)
    armazem.gravar_lista(linhas)
    return len(linhas), novas
