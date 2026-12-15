from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

from jobfinder.contratos import FonteDeVagas, Navegador
from jobfinder.dominio.controle import EstadoFonte
from jobfinder.dominio.erros import BloqueioDoSite, ErroDaFonte, PaginaMudou, ProibidoPeloRobots
from jobfinder.dominio.lista_vagas import LinhaVaga
from jobfinder.dominio.vaga import Vaga
from jobfinder.servicos.busca import atualizar_lista, rodar_busca
from tests.conftest import NavegadorFalso

HOJE = date(2026, 12, 15)
AGORA = datetime(2026, 12, 15, 9, 0, 0)


@dataclass
class ArmazemEmMemoria:
    controle: dict[str, EstadoFonte] = field(default_factory=dict)
    brutos: dict[str, list[Vaga]] = field(default_factory=dict)
    lista: list[LinhaVaga] = field(default_factory=list)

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

    def todas_as_vagas(self) -> list[Vaga]:
        return [v for vagas in self.brutos.values() for v in vagas]

    def ler_lista(self) -> list[LinhaVaga]:
        return list(self.lista)

    def gravar_lista(self, linhas: Sequence[LinhaVaga]) -> None:
        self.lista = list(linhas)


@dataclass
class FonteFalsa:
    nome: str = "falsa"
    erros: dict[str, ErroDaFonte] = field(default_factory=dict)
    termos_buscados: list[str] = field(default_factory=list)

    def buscar(self, navegador: Navegador, termo: str) -> list[Vaga]:
        self.termos_buscados.append(termo)
        if termo in self.erros:
            raise self.erros[termo]
        comum = Vaga("falsa:1", self.nome, "Comum", "E", "https://v/1", "p")
        propria = Vaga(f"falsa:{termo}", self.nome, termo, "E", f"https://v/{termo}", "p")
        return [comum, propria]


def rodar(fonte: FonteFalsa, armazem: ArmazemEmMemoria, termos: list[str]) -> str:
    fontes: dict[str, FonteDeVagas] = {fonte.nome: fonte}
    [r] = rodar_busca(fontes, NavegadorFalso, armazem, termos, hoje=HOJE, agora=lambda: AGORA)
    return r.descrever()


def test_junta_termos_e_tira_repetidas() -> None:
    armazem = ArmazemEmMemoria()
    texto = rodar(FonteFalsa(), armazem, ["a", " b ", ""])
    assert texto == "3 vagas (2 de 2 termos)"
    comum = next(v for v in armazem.brutos["falsa"] if v.id == "falsa:1")
    assert comum.termos == ["a", "b"]
    assert comum.coletada_em == "2026-12-15T09:00:00"
    assert armazem.controle["falsa"].ultima_rodada == "2026-12-15"


def test_nao_roda_duas_vezes_no_mesmo_dia() -> None:
    fonte, armazem = FonteFalsa(), ArmazemEmMemoria()
    rodar(fonte, armazem, ["a"])
    assert "já rodou hoje" in rodar(fonte, armazem, ["a"])
    assert fonte.termos_buscados == ["a"]


def test_bloqueio_para_e_registra() -> None:
    fonte = FonteFalsa(erros={"b": BloqueioDoSite("captcha")})
    armazem = ArmazemEmMemoria()
    texto = rodar(fonte, armazem, ["a", "b", "c"])
    assert "parou: bloqueada: captcha" in texto
    assert fonte.termos_buscados == ["a", "b"]
    estado = armazem.controle["falsa"]
    assert (estado.bloqueada_em, estado.ultima_rodada) == ("2026-12-15", "2026-12-15")


def test_robots_desliga_a_fonte() -> None:
    armazem = ArmazemEmMemoria()
    rodar(FonteFalsa(erros={"a": ProibidoPeloRobots("proibido")}), armazem, ["a"])
    assert armazem.controle["falsa"].desligada == "2026-12-15"
    assert "falsa" not in armazem.brutos
    assert "desligada" in rodar(FonteFalsa(), armazem, ["a"])


def test_pagina_mudou_para_sem_bloquear() -> None:
    armazem = ArmazemEmMemoria()
    texto = rodar(FonteFalsa(erros={"a": PaginaMudou("mudou")}), armazem, ["a"])
    assert "erro: mudou" in texto
    assert armazem.controle["falsa"] == EstadoFonte()


def test_atualizar_lista() -> None:
    armazem = ArmazemEmMemoria()
    rodar(FonteFalsa(), armazem, ["a"])
    assert atualizar_lista(armazem, HOJE) == (2, 2)
    assert atualizar_lista(armazem, HOJE) == (2, 0)


def test_sem_limite_diario_roda_duas_vezes() -> None:
    fonte, armazem = FonteFalsa(), ArmazemEmMemoria()
    fontes: dict[str, FonteDeVagas] = {fonte.nome: fonte}
    for _ in range(2):
        [r] = rodar_busca(
            fontes, NavegadorFalso, armazem, ["a"], hoje=HOJE, agora=lambda: AGORA, limite_diario=False
        )
        assert r.pulada is None
    assert fonte.termos_buscados == ["a", "a"]
