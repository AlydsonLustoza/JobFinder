"""Regras da lista de vagas (vagas.csv): colunas, mescla entre rodadas e proteção contra fórmulas."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, fields
from datetime import date

from jobfinder.dominio.filtros import Avaliacao
from jobfinder.dominio.texto import normalizar, uf
from jobfinder.dominio.vaga import Vaga


@dataclass(slots=True)
class LinhaVaga:
    nota: str = ""
    status: str = ""
    alertas: str = ""
    cargo: str = ""
    empresa: str = ""
    cidade: str = ""
    uf: str = ""
    modalidade: str = ""
    contrato: str = ""
    publicada_em: str = ""
    prazo: str = ""
    fonte: str = ""
    link: str = ""
    termo_buscado: str = ""
    vista_primeira_vez: str = ""
    ultima_coleta: str = ""
    observacoes: str = ""


# Título da coluna no CSV -> campo da LinhaVaga (mesma ordem).
COLUNAS: dict[str, str] = dict(
    zip(
        [
            "Nota",
            "Status",
            "Alertas",
            "Cargo",
            "Empresa",
            "Cidade",
            "UF",
            "Modalidade",
            "Contrato",
            "Publicada em",
            "Prazo",
            "Fonte",
            "Link",
            "Termo buscado",
            "Vista pela 1ª vez",
            "Última coleta",
            "Observações",
        ],
        [f.name for f in fields(LinhaVaga)],
        strict=True,
    )
)
# Preenchidas pela própria pessoa: são preservadas e não recebem a proteção contra fórmula.
CAMPOS_MANUAIS: frozenset[str] = frozenset({"nota", "status", "observacoes"})
COLUNAS_DESCARTADAS: tuple[str, ...] = ("Cargo", "Empresa", "Motivo", "Fonte", "Link", "Data")
STATUS_NOVO = "novo"
STATUS_VERIFICAR = "verificar"
STATUS_PERGUNTAR = "perguntar"
# Status que o sistema escreve sozinho. Qualquer outro (ex.: "candidatado") foi a pessoa que escreveu.
STATUS_AUTOMATICOS = frozenset({"", STATUS_NOVO, STATUS_VERIFICAR, STATUS_PERGUNTAR})
STATUS_DESCARTADA = "descartada pela pessoa"


def descartada_pela_pessoa(status: str) -> bool:
    """A pessoa tirou a vaga (status escrito à mão começando por "descart", ex.: "descartada pela pessoa"):
    sem perguntas sobre ela e fora das boas (decisão do usuário, 2026-12-17)."""
    return normalizar(status).startswith("descart")


def proteger_formula(texto: str) -> str:
    """Impede que um texto vindo de um site vire fórmula ao abrir no Excel (ex.: '=HYPERLINK(...)')."""
    return "'" + texto if texto[:1] in ("=", "+", "-", "@", "\t", "\r") else texto


def linha_de_csv(registro: Mapping[str, str | None]) -> LinhaVaga:
    return LinhaVaga(**{campo: registro.get(titulo) or "" for titulo, campo in COLUNAS.items()})


def linha_para_csv(linha: LinhaVaga) -> dict[str, str]:
    saida: dict[str, str] = {}
    for titulo, campo in COLUNAS.items():
        valor: str = getattr(linha, campo)
        saida[titulo] = valor if campo in CAMPOS_MANUAIS else proteger_formula(valor)
    return saida


def _linha(
    v: Vaga, anterior: LinhaVaga, hoje: date, *, status: str, alertas: str, nota: str | None = None
) -> LinhaVaga:
    coleta = (v.coletada_em or hoje.isoformat())[:10]
    return LinhaVaga(
        nota=anterior.nota if nota is None else nota,
        status=status,
        alertas=alertas,
        cargo=v.titulo,
        empresa=v.empresa,
        cidade=v.cidade,
        uf=uf(v.estado),
        modalidade=v.modalidade,
        contrato=v.contrato,
        publicada_em=v.publicada_em,
        prazo=v.prazo,
        fonte=v.fonte,
        link=v.link,
        termo_buscado=", ".join(v.termos),
        vista_primeira_vez=anterior.vista_primeira_vez or coleta,
        ultima_coleta=coleta,
        observacoes=anterior.observacoes,
    )


def _ordenar(linhas: Iterable[LinhaVaga]) -> list[LinhaVaga]:
    return sorted(linhas, key=lambda linha: (linha.ultima_coleta, linha.publicada_em), reverse=True)


def mesclar(antigas: Iterable[LinhaVaga], vagas: Iterable[Vaga], hoje: date) -> tuple[list[LinhaVaga], int]:
    """Junta as linhas já existentes com as vagas novas, sem filtro (busca de teste).
    A mesma vaga é reconhecida pelo link. Mantém Nota, Status e Observações.
    Devolve (linhas ordenadas, quantas vagas são novas)."""
    por_link: dict[str, LinhaVaga] = {linha.link: linha for linha in antigas if linha.link}
    ja_existiam = set(por_link)
    for v in vagas:
        if v.link:
            anterior = por_link.get(v.link, LinhaVaga())
            por_link[v.link] = _linha(v, anterior, hoje, status=anterior.status or STATUS_NOVO, alertas="")
    return _ordenar(por_link.values()), len(por_link.keys() - ja_existiam)


def montar_lista(
    antigas: Iterable[LinhaVaga],
    avaliacoes: Iterable[Avaliacao],
    hoje: date,
    notas: Mapping[str, tuple[str, str]] | None = None,
) -> tuple[list[LinhaVaga], int]:
    """A lista de vagas depois do filtro. Devolve (linhas ordenadas, quantas vagas são novas).

    - vaga descartada sai da lista (vai para descartadas.csv), a menos que a pessoa já tenha
      escrito um status nela (ex.: "candidatado"): aí fica, com o motivo em Alertas;
    - vaga que passou fica com o status "novo", ou "verificar" se tiver alertas;
    - vaga lida pela IA (``notas``: link -> (nota de 0 a 100, status)) recebe a nota na coluna Nota e o status
      do script ("novo", "verificar" ou "perguntar");
    - status escrito pela pessoa e Observações nunca são trocados;
    - linha antiga cuja vaga não está mais guardada (ex.: coletada há mais de 60 dias) sai,
      a menos que a pessoa tenha escrito um status nela."""
    antigas = list(antigas)
    ja_existiam = {linha.link for linha in antigas if linha.link}
    por_link: dict[str, LinhaVaga] = {
        linha.link: linha for linha in antigas if linha.link and linha.status not in STATUS_AUTOMATICOS
    }
    anteriores = {linha.link: linha for linha in antigas if linha.link}
    for av in avaliacoes:
        v = av.vaga
        if not v.link:
            continue
        anterior = anteriores.get(v.link)
        manual = anterior is not None and anterior.status not in STATUS_AUTOMATICOS
        if av.descarte and not manual:
            por_link.pop(v.link, None)
            continue
        if av.descarte:
            alertas = "descartada pelo filtro: " + "; ".join(av.descarte)
        else:
            alertas = "; ".join(av.alertas)
        automatico = STATUS_VERIFICAR if av.alertas else STATUS_NOVO
        letra: str | None = None
        if notas and v.link in notas:
            letra, automatico = notas[v.link]
        status = anterior.status if anterior is not None and manual else automatico
        por_link[v.link] = _linha(
            v, anterior or LinhaVaga(), hoje, status=status, alertas=alertas, nota=letra
        )
    return _ordenar(por_link.values()), len(por_link.keys() - ja_existiam)


def linhas_descartadas(
    avaliacoes: Iterable[Avaliacao], repetidas: Iterable[tuple[Vaga, Vaga]]
) -> list[dict[str, str]]:
    """Linhas de descartadas.csv: cada vaga descartada com o motivo (e as repetidas)."""

    def linha(v: Vaga, motivo: str) -> dict[str, str]:
        valores = (v.titulo, v.empresa, motivo, v.fonte, v.link, v.coletada_em[:10])
        return dict(zip(COLUNAS_DESCARTADAS, (proteger_formula(x) for x in valores), strict=True))

    linhas = [linha(av.vaga, "; ".join(av.descarte)) for av in avaliacoes if av.descarte]
    linhas += [linha(rep, f"repetida (a mesma vaga está em {dona.link})") for rep, dona in repetidas]
    return linhas
