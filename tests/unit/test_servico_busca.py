from dataclasses import dataclass, field
from datetime import date, datetime

from jobfinder.contratos import FonteDeVagas, Navegador
from jobfinder.dominio.controle import EstadoFonte
from jobfinder.dominio.erros import BloqueioDoSite, ErroDaFonte, PaginaMudou, ProibidoPeloRobots
from jobfinder.dominio.filtros import SEM_RECORTE, Recorte
from jobfinder.dominio.vaga import Vaga
from jobfinder.servicos.busca import atualizar_lista, pagina_antiga, paginas_por_recorte, rodar_busca
from tests.conftest import ArmazemEmMemoria, NavegadorFalso

HOJE = date(2026, 12, 15)
AGORA = datetime(2026, 12, 15, 9, 0, 0)


@dataclass
class FonteFalsa:
    nome: str = "falsa"
    erros: dict[str, ErroDaFonte] = field(default_factory=dict)
    termos_buscados: list[str] = field(default_factory=list)
    pedidos: list[tuple[frozenset[str], str]] = field(default_factory=list)
    filtra_estado: bool = True

    def buscar(
        self,
        navegador: Navegador,
        termo: str,
        recorte: Recorte = SEM_RECORTE,
        pagina: int = 1,
    ) -> list[Vaga]:
        self.pedidos.append((recorte.modalidades, recorte.estado))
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


REMOTO = Recorte(frozenset({"remoto"}))
NO_ESTADO = Recorte(frozenset({"hibrido", "presencial"}), "Pernambuco")


def test_passa_os_recortes_para_a_fonte() -> None:
    gupy, outra = FonteFalsa("gupy"), FonteFalsa("outra", filtra_estado=False)
    fontes: dict[str, FonteDeVagas] = {"gupy": gupy, "outra": outra}
    armazem = ArmazemEmMemoria()
    rodar_busca(fontes, NavegadorFalso, armazem, ["a"], hoje=HOJE, recortes=(REMOTO, NO_ESTADO))
    assert gupy.pedidos == [(frozenset({"remoto"}), ""), (frozenset({"hibrido", "presencial"}), "Pernambuco")]
    assert outra.pedidos == [(frozenset(), "")]  # sem filtro de estado: uma busca só, sem filtro
    assert [v.termos for v in armazem.brutos["gupy"]] == [["a"], ["a"]]  # sem termo repetido
    sem = FonteFalsa()
    rodar(sem, ArmazemEmMemoria(), ["a"])
    assert sem.pedidos == [(frozenset(), "")]


def test_paginas_divididas_entre_os_recortes() -> None:
    assert paginas_por_recorte(3, 1) == [3]
    assert paginas_por_recorte(3, 2) == [2, 1]
    assert paginas_por_recorte(5, 3) == [2, 2, 1]
    assert paginas_por_recorte(3, 4) == [1, 1, 1, 1]  # pelo menos uma por recorte
    assert paginas_por_recorte(3, 0) == []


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


@dataclass
class FontePaginada:
    """Páginas fixas por número; pedidos guarda as páginas pedidas."""

    paginas: dict[int, list[str]]
    nome: str = "paginada"
    pedidos: list[int] = field(default_factory=list)
    datas: dict[int, str] = field(default_factory=dict)  # data de publicação das vagas de cada página
    filtra_estado: bool = False

    def buscar(
        self,
        navegador: Navegador,
        termo: str,
        recorte: Recorte = SEM_RECORTE,
        pagina: int = 1,
    ) -> list[Vaga]:
        self.pedidos.append(pagina)
        data = self.datas.get(pagina, "")
        return [
            Vaga(f"p:{i}", self.nome, i, "E", f"https://v/{i}", "p", publicada_em=data)
            for i in self.paginas.get(pagina, [])
        ]


def _paginada(
    paginas: dict[int, list[str]], maximo: int, datas: dict[int, str] | None = None
) -> tuple[FontePaginada, int]:
    fonte = FontePaginada(paginas, datas=datas or {})
    armazem = ArmazemEmMemoria()
    fontes: dict[str, FonteDeVagas] = {fonte.nome: fonte}
    rodar_busca(fontes, NavegadorFalso, armazem, ["a"], hoje=HOJE, paginas=maximo)
    return fonte, len(armazem.brutos["paginada"])


def test_le_varias_paginas_ate_o_maximo() -> None:
    fonte, total = _paginada({1: ["1", "2"], 2: ["3", "4"], 3: ["5", "6"], 4: ["7", "8"]}, 3)
    assert (fonte.pedidos, total) == ([1, 2, 3], 6)


def test_para_na_pagina_menor_ou_sem_novidade() -> None:
    assert _paginada({1: ["1", "2"], 2: ["3"], 3: ["4", "5"]}, 3)[0].pedidos == [1, 2]
    assert _paginada({1: ["1", "2"], 2: ["1", "2"], 3: ["4", "5"]}, 3)[0].pedidos == [1, 2]
    assert _paginada({}, 3)[0].pedidos == [1]


def test_para_quando_a_pagina_ja_e_de_vagas_antigas() -> None:
    paginas = {1: ["1", "2"], 2: ["3", "4"], 3: ["5", "6"]}
    # página 2 com vagas de mais de 30 dias: a 3 nem é pedida
    fonte, total = _paginada(paginas, 3, {1: "2026-12-10", 2: "2026-10-01", 3: "2026-09-01"})
    assert (fonte.pedidos, total) == ([1, 2], 4)
    # sem datas (99jobs): lê até o máximo
    assert _paginada(paginas, 3)[0].pedidos == [1, 2, 3]


def test_pagina_antiga() -> None:
    nova = Vaga("a", "f", "t", "E", "l", "p", publicada_em="2026-12-10")
    velha = Vaga("b", "f", "t", "E", "l", "p", publicada_em="2026-10-10")
    sem_data = Vaga("c", "f", "t", "E", "l", "p")
    assert pagina_antiga([nova, velha], "2026-11-15")
    assert not pagina_antiga([nova, nova, velha], "2026-11-15")
    assert not pagina_antiga([sem_data, sem_data], "2026-11-15")
    assert not pagina_antiga([], "2026-11-15")
