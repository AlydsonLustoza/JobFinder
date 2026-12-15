"""Modelo de uma vaga encontrada por um robô de busca ou colada pela pessoa."""

import ipaddress
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass, field, fields, replace
from datetime import date, timedelta
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from jobfinder.dominio.erros import EntradaInvalida


@dataclass(slots=True)
class Vaga:
    id: str  # "<fonte>:<id na fonte>"
    fonte: str
    titulo: str
    empresa: str
    link: str
    pagina_busca: str
    cidade: str = ""
    estado: str = ""  # sigla (SP, RJ...)
    modalidade: str = ""  # remoto, hibrido, presencial ou o texto da fonte
    contrato: str = ""  # CLT, PJ, estagio... ou o texto da fonte
    nivel: str = ""
    publicada_em: str = ""  # AAAA-MM-DD
    prazo: str = ""  # AAAA-MM-DD
    pcd: bool | None = None
    salario: str = ""  # como a fonte informa, ex.: "R$ 1.800,00"
    descricao: str = ""
    termos: list[str] = field(default_factory=list)  # termos de busca que trouxeram a vaga
    coletada_em: str = ""  # AAAA-MM-DDTHH:MM:SS

    def para_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def de_dict(cls, dados: Mapping[str, Any]) -> "Vaga":
        """Monta a vaga a partir de um JSON gravado pelo próprio sistema, conferindo os campos."""
        nomes = {f.name for f in fields(cls)}
        obrigatorios = {"id", "fonte", "titulo", "empresa", "link", "pagina_busca"}
        faltando = obrigatorios - dados.keys()
        if faltando:
            raise ValueError(f"Vaga sem os campos: {', '.join(sorted(faltando))}")
        valores: dict[str, Any] = {}
        for nome in nomes & dados.keys():
            valor = dados[nome]
            if nome == "termos":
                valores[nome] = [str(t) for t in valor] if isinstance(valor, list) else []
            elif nome == "pcd":
                valores[nome] = valor if isinstance(valor, bool) else None
            else:
                valores[nome] = "" if valor is None else str(valor)
        return cls(**valores)


# ---- detalhes lidos da página da própria vaga (ex.: 99jobs, cuja busca não traz a descrição) ----------


@dataclass(slots=True)
class DetalheVaga:
    lido_em: str  # AAAA-MM-DD
    sem_conteudo: bool = False  # a página não tinha os dados: não abrir de novo
    descricao: str = ""
    publicada_em: str = ""
    prazo: str = ""
    contrato: str = ""
    modalidade: str = ""
    salario: str = ""

    def para_dict(self) -> dict[str, Any]:
        return {k: v for k, v in asdict(self).items() if v}

    @classmethod
    def de_dict(cls, dados: Mapping[str, Any]) -> "DetalheVaga":
        texto = {f.name: str(dados.get(f.name) or "") for f in fields(cls) if f.name not in {"sem_conteudo"}}
        return cls(**texto, sem_conteudo=dados.get("sem_conteudo") is True)


def completar(vaga: Vaga, detalhe: DetalheVaga) -> Vaga:
    """Preenche só os campos que a busca deixou vazios."""
    campos = ("descricao", "publicada_em", "prazo", "contrato", "modalidade", "salario")
    novos = {c: getattr(detalhe, c) for c in campos if not getattr(vaga, c) and getattr(detalhe, c)}
    return replace(vaga, **novos) if novos else vaga


@dataclass(frozen=True, slots=True)
class PaginaDeVaga:
    """O que foi lido da página de uma vaga (link colado ou vaga da 99jobs)."""

    estruturado: bool  # a página tinha os dados de vaga (JobPosting)
    titulo: str = ""
    empresa: str = ""
    cidade: str = ""
    estado: str = ""
    modalidade: str = ""
    contrato: str = ""
    publicada_em: str = ""
    prazo: str = ""
    salario: str = ""
    descricao: str = ""

    def como_detalhe(self, lido_em: str) -> DetalheVaga:
        return DetalheVaga(
            lido_em=lido_em,
            sem_conteudo=not self.estruturado,
            descricao=self.descricao if self.estruturado else "",
            publicada_em=self.publicada_em,
            prazo=self.prazo,
            contrato=self.contrato,
            modalidade=self.modalidade,
            salario=self.salario,
        )


# ---- histórico: as vagas de cada fonte se acumulam entre as rodadas -------------------------------------

DIAS_NO_HISTORICO = 60


def acumular(anteriores: Iterable[Vaga], novas: Iterable[Vaga], hoje: date) -> list[Vaga]:
    """Junta a rodada nova ao histórico da fonte (a mesma vaga é reconhecida pelo id).
    A versão nova substitui a antiga, guardando os termos das duas. Vagas não vistas há mais de
    DIAS_NO_HISTORICO dias saem do histórico."""
    por_id = {v.id: v for v in anteriores}
    for v in novas:
        antiga = por_id.get(v.id)
        termos = list(dict.fromkeys([*(antiga.termos if antiga else []), *v.termos]))
        por_id[v.id] = replace(v, termos=termos)
    limite = (hoje - timedelta(days=DIAS_NO_HISTORICO)).isoformat()
    return [v for v in por_id.values() if (v.coletada_em or "9999")[:10] >= limite]


# ---- link colado pela pessoa -------------------------------------------------------------------------

_HOSTS_INTERNOS = ("localhost", ".localhost", ".local", ".internal", ".lan", ".home")


def conferir_link(texto: str) -> str:
    """Confere o link de vaga colado pela pessoa e devolve-o limpo (sem o trecho depois do #).
    Recusa o que não for página pública: outro protocolo, endereço IP ou nome de rede interna."""
    url = texto.strip()
    partes = urlsplit(url)
    host = (partes.hostname or "").lower()
    if partes.scheme not in {"http", "https"} or not host:
        raise EntradaInvalida(f"Link inválido: {texto!r}. Copie o endereço completo, começando com https://")
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        raise EntradaInvalida("O link precisa ter o nome do site, não um número de IP.")
    if host == "localhost" or host.endswith(_HOSTS_INTERNOS) or "." not in host:
        raise EntradaInvalida(f"O link {host!r} não é de um site público.")
    return urlunsplit((partes.scheme, partes.netloc, partes.path, partes.query, ""))
