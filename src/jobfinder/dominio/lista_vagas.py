"""Regras da lista de vagas (vagas.csv): colunas, mescla entre rodadas e proteção contra fórmulas."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, fields
from datetime import date

from jobfinder.dominio.texto import uf
from jobfinder.dominio.vaga import Vaga


@dataclass(slots=True)
class LinhaVaga:
    nota: str = ""
    status: str = ""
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


def mesclar(antigas: Iterable[LinhaVaga], vagas: Iterable[Vaga], hoje: date) -> tuple[list[LinhaVaga], int]:
    """Junta as linhas já existentes com as vagas novas (a mesma vaga é reconhecida pelo link).
    Mantém Nota, Status e Observações. Devolve (linhas ordenadas, quantas vagas são novas)."""
    por_link: dict[str, LinhaVaga] = {linha.link: linha for linha in antigas if linha.link}
    ja_existiam = set(por_link)
    for v in vagas:
        if not v.link:
            continue
        anterior = por_link.get(v.link, LinhaVaga())
        coleta = (v.coletada_em or hoje.isoformat())[:10]
        por_link[v.link] = LinhaVaga(
            nota=anterior.nota,
            status=anterior.status or STATUS_NOVO,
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
    ordem = sorted(
        por_link.values(), key=lambda linha: (linha.ultima_coleta, linha.publicada_em), reverse=True
    )
    return ordem, len(por_link.keys() - ja_existiam)
