"""Peças falsas e exemplos usados pelos testes. Nenhum teste acessa a internet."""

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

from jobfinder.dominio.controle import EstadoFonte
from jobfinder.dominio.lista_vagas import LinhaVaga
from jobfinder.dominio.vaga import DetalheVaga, Vaga


@dataclass
class RespostaFalsa:
    status_code: int = 200
    text: str = ""
    url: str = "https://exemplo.com/busca"
    bruto: bytes | None = None  # os bytes como vieram (padrão: o texto em UTF-8)
    headers: dict[str, str] = field(default_factory=lambda: {"Content-Type": "text/html; charset=utf-8"})

    @property
    def ok(self) -> bool:
        return self.status_code < 400

    @property
    def content(self) -> bytes:
        return self.bruto if self.bruto is not None else self.text.encode("utf-8")


@dataclass
class SessaoFalsa:
    """Responde pelo endereço; robots.txt sem regras se não for informado."""

    respostas: dict[str, RespostaFalsa] = field(default_factory=dict)
    pedidos: list[str] = field(default_factory=list)
    enviados: list[str] = field(default_factory=list)

    def post(
        self, url: str, *, data: str, headers: Mapping[str, str], timeout: float, allow_redirects: bool
    ) -> RespostaFalsa:
        self.enviados.append(data)
        return self.get(url, timeout=timeout, allow_redirects=allow_redirects)

    def get(self, url: str, *, timeout: float, allow_redirects: bool) -> RespostaFalsa:
        self.pedidos.append(url)
        if url in self.respostas:
            return self.respostas[url]
        if url.endswith("/robots.txt"):
            return RespostaFalsa(404, "", url)
        return RespostaFalsa(200, "ok", url)


@dataclass
class NavegadorFalso:
    paginas: dict[str, str] = field(default_factory=dict)
    erro: Exception | None = None

    pedidos: list[str] = field(default_factory=list)
    enviados: list[tuple[str, dict[str, object]]] = field(default_factory=list)
    destinos: dict[str, str] = field(default_factory=dict)  # link encurtado -> destino

    def pegar(self, url: str) -> str:
        if self.erro:
            raise self.erro
        self.pedidos.append(url)
        return self.paginas.get(url, "")

    def enviar(self, url: str, dados: Mapping[str, object]) -> str:
        if self.erro:
            raise self.erro
        self.enviados.append((url, dict(dados)))
        return self.paginas.get(url, "")

    def destino(self, url: str) -> str:
        if self.erro:
            raise self.erro
        self.pedidos.append(url)
        return self.destinos.get(url, url)


def pagina_gupy(itens: list[dict[str, object]]) -> str:
    """Resposta da busca da Gupy (JSON), como a do portal."""
    return json.dumps({"data": itens, "pagination": {"total": len(itens), "limit": 100, "offset": 0}})


ITEM_GUPY: dict[str, object] = {
    "id": 101,
    "name": "Auxiliar Administrativo",
    "careerPageName": "Empresa Exemplo",
    "city": "Recife",
    "state": "Pernambuco",
    "workplaceType": "remote",
    "type": "vacancy_type_effective",
    "publishedDate": "2026-12-15T10:00:00.000Z",
    "applicationDeadline": "2027-01-15T00:00:00.000Z",
    "disabilities": True,
    "description": "<p>Atender clientes &amp; organizar documentos.</p>",
    "jobUrl": "https://exemplo.gupy.io/job/101",
}

PAGINA_99JOBS = """
<div class="opportunities-list-highlight">
  <a class="opportunity-card" href="https://99jobs.com/empresa-x/jobs/555-assistente-de-atendimento-ao-cliente?utm_source=tagportal&amp;utm_id=001">
    <div class="opportunity-card-content">
      <h1>Assistente de Atendimento ao...</h1>
      <div class="opportunity-labels">
        <span class="opportunity-label opportunity-label-level"> Assistente </span>
        <span class="opportunity-label opportunity-label-acting-mode">Híbrido</span>
      </div>
      <div class="opportunity-address"><img alt="" /><p> Campinas, SP </p></div>
      <div class="opportunity-card-footer">
        <div class="opportunity-company-infos">
          <h2> EMPRESA X LTDA </h2>
        </div>
      </div>
    </div>
  </a>
</div>
"""


@pytest.fixture
def vaga() -> Vaga:
    return Vaga(
        id="gupy:1",
        fonte="gupy",
        titulo="Atendente",
        empresa="Empresa",
        link="https://exemplo/1",
        pagina_busca="https://portal.gupy.io/api/job-search/jobs?jobName=atendente",
        estado="São Paulo",
        coletada_em="2026-12-15T10:00:00",
        termos=["atendente"],
    )


@dataclass
class ArmazemEmMemoria:
    """Armazém de vagas em memória, para testar os serviços sem disco."""

    controle: dict[str, EstadoFonte] = field(default_factory=dict)
    brutos: dict[str, list[Vaga]] = field(default_factory=dict)
    lista: list[LinhaVaga] = field(default_factory=list)
    detalhes: dict[str, DetalheVaga] = field(default_factory=dict)
    candidatas: list[Mapping[str, Any]] = field(default_factory=list)
    descartadas: list[dict[str, str]] = field(default_factory=list)
    avaliacoes: dict[str, Any] = field(default_factory=dict)
    para_leitura: dict[str, str] = field(default_factory=dict)
    perguntas: str = ""

    @property
    def arquivo_da_lista(self) -> Path:
        return Path("vagas.csv")

    def ler_controle(self) -> dict[str, EstadoFonte]:
        return dict(self.controle)

    def gravar_controle(self, controle: dict[str, EstadoFonte]) -> None:
        self.controle = dict(controle)

    def gravar_bruto(
        self, fonte: str, termos: Sequence[str], vagas: Sequence[Vaga], quando: datetime
    ) -> None:
        self.brutos[fonte] = list(vagas)

    def vagas_da_fonte(self, fonte: str) -> list[Vaga]:
        return list(self.brutos.get(fonte, []))

    def todas_as_vagas(self) -> list[Vaga]:
        return [v for vagas in self.brutos.values() for v in vagas]

    def ler_detalhes(self) -> dict[str, DetalheVaga]:
        return dict(self.detalhes)

    def gravar_detalhes(self, detalhes: Mapping[str, DetalheVaga]) -> None:
        self.detalhes = dict(detalhes)

    def gravar_candidatas(self, vagas: Sequence[Mapping[str, Any]], quando: datetime) -> None:
        self.candidatas = list(vagas)

    def gravar_descartadas(self, linhas: Sequence[dict[str, str]]) -> None:
        self.descartadas = list(linhas)

    def ler_avaliacoes(self) -> dict[str, Any]:
        return dict(self.avaliacoes)

    def gravar_para_leitura(self, textos: Mapping[str, str]) -> None:
        self.para_leitura = dict(textos)

    def gravar_perguntas(self, texto: str) -> None:
        self.perguntas = texto

    def ler_lista(self) -> list[LinhaVaga]:
        return list(self.lista)

    def gravar_lista(self, linhas: Sequence[LinhaVaga]) -> None:
        self.lista = list(linhas)
