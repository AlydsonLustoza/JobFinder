"""Navegador educado usado pelos robôs (limites da seção 7.3 do plano):
confere o robots.txt, faz pausa entre requisições, nunca faz login e para em 403/429/captcha."""

import logging
import re
import time
import urllib.robotparser
from collections.abc import Callable
from typing import Protocol
from urllib.parse import urlsplit

import requests

from jobfinder.dominio.erros import BloqueioDoSite, ErroDeRede, ProibidoPeloRobots

AGENTE = "JobFinder/0.2 (busca pessoal de emprego, uso nao comercial)"
SINAIS_DE_BLOQUEIO = ("captcha", "recaptcha", "hcaptcha", "cf-challenge", "are you a robot", "você é um robô")
SINAIS_DE_LOGIN = ("/login", "/sign_in", "/signin", "/entrar", "login.")
BLOQUEIO_HTTP = frozenset({401, 403, 429})
# Script carregado pela página (ex.: o reCAPTCHA do formulário de candidatura) não é bloqueio:
# só conta o que aparece fora das tags <script>.
_SCRIPTS = re.compile(r"<script\b[^>]*>.*?</script\s*>", re.S | re.I)
log = logging.getLogger(__name__)


class RespostaHTTP(Protocol):
    @property
    def status_code(self) -> int: ...
    @property
    def text(self) -> str: ...
    @property
    def url(self) -> str: ...
    @property
    def ok(self) -> bool: ...


class SessaoHTTP(Protocol):
    """O que o navegador usa de uma sessão HTTP (requests.Session cumpre este contrato)."""

    def get(self, url: str, *, timeout: float, allow_redirects: bool) -> RespostaHTTP: ...


def criar_sessao() -> requests.Session:
    sessao = requests.Session()
    sessao.headers.update({"User-Agent": AGENTE, "Accept-Language": "pt-BR,pt;q=0.9"})
    return sessao


def parece_bloqueio(pagina: str) -> bool:
    """A página é um desafio de captcha ou de verificação de robô?"""
    visivel = _SCRIPTS.sub(" ", pagina[:200_000])[:20000].lower()
    return any(s in visivel for s in SINAIS_DE_BLOQUEIO)


class NavegadorEducado:
    """Uma instância por fonte e por rodada: reaproveita a conexão e lembra o robots.txt de cada site."""

    def __init__(
        self,
        sessao: SessaoHTTP,
        *,
        pausa: float = 5.0,
        tempo_limite: float = 30.0,
        dormir: Callable[[float], None] = time.sleep,
        relogio: Callable[[], float] = time.monotonic,
    ) -> None:
        self._sessao = sessao
        self._pausa = pausa
        self._tempo_limite = tempo_limite
        self._dormir = dormir
        self._relogio = relogio
        self._ultima: float | None = None
        self._robots: dict[str, urllib.robotparser.RobotFileParser] = {}

    def _esperar(self) -> None:
        if self._ultima is not None:
            falta = self._pausa - (self._relogio() - self._ultima)
            if falta > 0:
                self._dormir(falta)
        self._ultima = self._relogio()

    def _get(self, url: str) -> RespostaHTTP:
        self._esperar()
        try:
            resp = self._sessao.get(url, timeout=self._tempo_limite, allow_redirects=True)
        except requests.RequestException as e:
            raise ErroDeRede(f"Falha ao acessar {url}: {type(e).__name__}.") from e
        log.debug("GET %s -> %s", url, resp.status_code, extra={"url": url, "status": resp.status_code})
        if resp.status_code in BLOQUEIO_HTTP:
            raise BloqueioDoSite(f"O site respondeu com erro {resp.status_code} em {url}.")
        return resp

    def _regras(self, url: str) -> urllib.robotparser.RobotFileParser:
        partes = urlsplit(url)
        base = f"{partes.scheme}://{partes.netloc}"
        if base not in self._robots:
            resp = self._get(base + "/robots.txt")
            regras = urllib.robotparser.RobotFileParser()
            # robots.txt inexistente (404) = sem regras: lista vazia libera tudo.
            regras.parse(resp.text.splitlines() if resp.ok else [])
            self._robots[base] = regras
        return self._robots[base]

    def pegar(self, url: str) -> str:
        if not self._regras(url).can_fetch(AGENTE, url):
            raise ProibidoPeloRobots(f"O robots.txt não permite acessar {url}.")
        resp = self._get(url)
        final = urlsplit(resp.url.lower())
        if any(s in final.netloc + final.path for s in SINAIS_DE_LOGIN):
            raise BloqueioDoSite(f"O site pediu login ({resp.url}). O robô não faz login.")
        if parece_bloqueio(resp.text):
            raise BloqueioDoSite(f"O site mostrou um captcha ou verificação de robô em {url}.")
        if not resp.ok:
            raise ErroDeRede(f"O site respondeu com erro {resp.status_code} em {url}.")
        return resp.text
