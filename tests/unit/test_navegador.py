import pytest
import requests

from jobfinder.dominio.erros import BloqueioDoSite, ErroDeRede, ProibidoPeloRobots
from jobfinder.infra.navegador import AGENTE, NavegadorEducado, criar_sessao, parece_bloqueio
from jobfinder.versao import versao
from tests.conftest import RespostaFalsa, SessaoFalsa

ROBOTS = "https://x.com/robots.txt"
BUSCA = "https://x.com/busca"


def navegador(sessao: SessaoFalsa, esperas: list[float] | None = None) -> NavegadorEducado:
    relogio = iter([0.0, 1.0, 2.0, 3.0, 4.0, 5.0])
    return NavegadorEducado(
        sessao,
        pausa=5.0,
        dormir=(esperas.append if esperas is not None else lambda _: None),
        relogio=lambda: next(relogio),
    )


def test_pagina_liberada() -> None:
    sessao = SessaoFalsa({BUSCA: RespostaFalsa(200, "vagas", BUSCA)})
    assert navegador(sessao).pegar(BUSCA) == "vagas"
    assert sessao.pedidos == [ROBOTS, BUSCA]


def test_enviar_json() -> None:
    sessao = SessaoFalsa({BUSCA: RespostaFalsa(200, "[]", BUSCA)})
    assert navegador(sessao).enviar(BUSCA, {"locale": "pt"}) == "[]"
    assert sessao.pedidos == [ROBOTS, BUSCA]
    assert sessao.enviados == ['{"locale": "pt"}']


def test_enviar_respeita_o_robots() -> None:
    sessao = SessaoFalsa({ROBOTS: RespostaFalsa(200, "User-agent: *\nDisallow: /busca", ROBOTS)})
    with pytest.raises(ProibidoPeloRobots):
        navegador(sessao).enviar(BUSCA, {})
    assert sessao.enviados == []


def test_robots_e_lido_uma_vez_por_site() -> None:
    sessao = SessaoFalsa()
    nav = navegador(sessao)
    nav.pegar(BUSCA)
    nav.pegar(BUSCA + "?p=2")
    assert sessao.pedidos.count(ROBOTS) == 1


def test_pausa_entre_requisicoes() -> None:
    esperas: list[float] = []
    navegador(SessaoFalsa(), esperas).pegar(BUSCA)
    assert esperas == [4.0]  # 5 s de pausa menos 1 s que já passou


def test_robots_proibe() -> None:
    sessao = SessaoFalsa({ROBOTS: RespostaFalsa(200, "User-agent: *\nDisallow: /busca", ROBOTS)})
    with pytest.raises(ProibidoPeloRobots):
        navegador(sessao).pegar(BUSCA)
    assert BUSCA not in sessao.pedidos


@pytest.mark.parametrize("codigo", [401, 403, 429])
def test_bloqueio_http(codigo: int) -> None:
    with pytest.raises(BloqueioDoSite):
        navegador(SessaoFalsa({BUSCA: RespostaFalsa(codigo, "", BUSCA)})).pegar(BUSCA)


def test_bloqueio_no_robots() -> None:
    with pytest.raises(BloqueioDoSite):
        navegador(SessaoFalsa({ROBOTS: RespostaFalsa(403, "", ROBOTS)})).pegar(BUSCA)


def test_captcha() -> None:
    sessao = SessaoFalsa({BUSCA: RespostaFalsa(200, "<div class='g-recaptcha'>", BUSCA)})
    with pytest.raises(BloqueioDoSite, match="captcha"):
        navegador(sessao).pegar(BUSCA)


def test_pedido_de_login() -> None:
    sessao = SessaoFalsa({BUSCA: RespostaFalsa(200, "entre", "https://x.com/users/sign_in")})
    with pytest.raises(BloqueioDoSite, match="login"):
        navegador(sessao).pegar(BUSCA)


def test_erro_do_servidor() -> None:
    with pytest.raises(ErroDeRede):
        navegador(SessaoFalsa({BUSCA: RespostaFalsa(500, "", BUSCA)})).pegar(BUSCA)


def test_falha_de_conexao_vira_erro_de_rede() -> None:
    class SessaoQueFalha(SessaoFalsa):
        def get(self, url: str, *, timeout: float, allow_redirects: bool) -> RespostaFalsa:
            raise requests.ConnectionError("sem internet")

    with pytest.raises(ErroDeRede):
        navegador(SessaoQueFalha()).pegar(BUSCA)


def test_sessao_real_se_identifica() -> None:
    sessao = criar_sessao()
    try:
        assert sessao.headers["User-Agent"] == AGENTE
    finally:
        sessao.close()


def test_script_de_recaptcha_nao_e_bloqueio() -> None:
    pagina = "<html><script src=https://www.google.com/recaptcha/api.js async></script><h1>Vaga</h1></html>"
    assert not parece_bloqueio(pagina)
    assert not parece_bloqueio("<script>var captcha = 1;</script><p>Atendente</p>")
    assert parece_bloqueio("<script src=x.js></script><div class='g-recaptcha'></div>")
    assert parece_bloqueio("<title>Are you a robot?</title>")


def test_agente_mostra_a_versao() -> None:
    assert AGENTE.startswith(f"JobFinder/{versao()} ")


def test_pagina_utf8_sem_charset_no_cabecalho() -> None:
    """O site não diz o charset: a biblioteca supõe latin-1 ("PrÃ©-requisitos"); vale o UTF-8."""
    bruto = "<p>Pré-requisitos</p>".encode()
    resposta = RespostaFalsa(200, bruto.decode("latin-1"), BUSCA, bruto, {"Content-Type": "text/html"})
    assert navegador(SessaoFalsa({BUSCA: resposta})).pegar(BUSCA) == "<p>Pré-requisitos</p>"


def test_pagina_latin1_sem_charset_fica_como_veio() -> None:
    bruto = "<p>Ação</p>".encode("latin-1")
    resposta = RespostaFalsa(200, "<p>Ação</p>", BUSCA, bruto, {"Content-Type": "text/html"})
    assert navegador(SessaoFalsa({BUSCA: resposta})).pegar(BUSCA) == "<p>Ação</p>"


def test_destino_de_link_encurtado_sem_abrir() -> None:
    curto = "https://exemplo.com/abc"
    sessao = SessaoFalsa(
        {curto: RespostaFalsa(301, "", curto, headers={"Location": "https://destino.com/vaga?x=1"})}
    )
    assert navegador(sessao).destino(curto) == "https://destino.com/vaga?x=1"
    assert "https://destino.com/vaga?x=1" not in sessao.pedidos  # o destino não foi aberto
    assert navegador(SessaoFalsa({})).destino(curto) == curto  # sem redirecionamento


def test_destino_respeita_robots_e_bloqueio() -> None:
    curto = "https://exemplo.com/abc"
    proibido = SessaoFalsa(
        {"https://exemplo.com/robots.txt": RespostaFalsa(200, "User-agent: *\nDisallow: /")}
    )
    with pytest.raises(ProibidoPeloRobots):
        navegador(proibido).destino(curto)
    with pytest.raises(BloqueioDoSite):
        navegador(SessaoFalsa({curto: RespostaFalsa(403, "", curto)})).destino(curto)
