"""Navegador educado usado pelos robôs (limites da seção 6 do plano):
confere o robots.txt, faz pausa entre requisições, nunca faz login e para em 403/429/captcha."""

import json
import logging
import re
import time
import urllib.robotparser
from collections.abc import Callable, Mapping
from typing import Protocol
from urllib.parse import urljoin, urlsplit

import requests

from jobfinder.dominio.erros import BloqueioDoSite, ErroDeRede, ProibidoPeloRobots
from jobfinder.versao import versao

AGENTE = f"JobFinder/{versao()} (busca pessoal de emprego, uso nao comercial)"
SINAIS_DE_BLOQUEIO = ("captcha", "recaptcha", "hcaptcha", "cf-challenge", "are you a robot", "você é um robô")
SINAIS_DE_LOGIN = ("/login", "/sign_in", "/signin", "/entrar", "login.")
BLOQUEIO_HTTP = frozenset({401, 403, 429})
REDIRECIONAMENTO = frozenset({301, 302, 303, 307, 308})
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
    @property
    def content(self) -> bytes: ...
    @property
    def headers(self) -> Mapping[str, str]: ...


class SessaoHTTP(Protocol):
    """O que o navegador usa de uma sessão HTTP (requests.Session cumpre este contrato)."""

    def get(self, url: str, *, timeout: float, allow_redirects: bool) -> RespostaHTTP: ...
    def post(
        self, url: str, *, data: str, headers: Mapping[str, str], timeout: float, allow_redirects: bool
    ) -> RespostaHTTP: ...


def criar_sessao() -> requests.Session:
    sessao = requests.Session()
    sessao.headers.update({"User-Agent": AGENTE, "Accept-Language": "pt-BR,pt;q=0.9"})
    return sessao


def texto_da_resposta(resp: RespostaHTTP) -> str:
    """Texto da resposta. Sem charset no cabeçalho, a biblioteca supõe latin-1 e quebra os acentos de
    página UTF-8 (ex.: as páginas dos programas da Cia de Talentos, 2026-12-17): nesse caso tenta UTF-8
    primeiro."""
    if "charset" in resp.headers.get("Content-Type", "").lower():
        return resp.text
    try:
        return resp.content.decode("utf-8")
    except UnicodeDecodeError:
        return resp.text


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

    def _get(self, url: str, dados: Mapping[str, object] | None = None) -> RespostaHTTP:
        """GET, ou POST com ``dados`` em JSON (só para o endereço de dados de uma busca pública)."""
        self._esperar()
        try:
            if dados is None:
                resp = self._sessao.get(url, timeout=self._tempo_limite, allow_redirects=True)
            else:
                resp = self._sessao.post(
                    url,
                    data=json.dumps(dados),
                    headers={"Content-Type": "application/json", "Accept": "application/json"},
                    timeout=self._tempo_limite,
                    allow_redirects=True,
                )
        except requests.RequestException as e:
            raise ErroDeRede(f"Falha ao acessar {url}: {type(e).__name__}.") from e
        metodo = "GET" if dados is None else "POST"
        log.debug(
            "%s %s -> %s", metodo, url, resp.status_code, extra={"url": url, "status": resp.status_code}
        )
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
        return self._pedir(url, None)

    def enviar(self, url: str, dados: Mapping[str, object]) -> str:
        """POST com ``dados`` em JSON, com as mesmas regras do ``pegar`` (robots.txt, pausa, bloqueio)."""
        return self._pedir(url, dados)

    def destino(self, url: str) -> str:
        """Para onde um link (ex.: encurtado) leva, sem abrir o destino: um pedido que não segue o
        redirecionamento. Mesmas regras do ``pegar``. Sem redirecionamento, devolve o próprio endereço."""
        if not self._regras(url).can_fetch(AGENTE, url):
            raise ProibidoPeloRobots(f"O robots.txt não permite acessar {url}.")
        self._esperar()
        try:
            resp = self._sessao.get(url, timeout=self._tempo_limite, allow_redirects=False)
        except requests.RequestException as e:
            raise ErroDeRede(f"Falha ao acessar {url}: {type(e).__name__}.") from e
        if resp.status_code in BLOQUEIO_HTTP:
            raise BloqueioDoSite(f"O site respondeu com erro {resp.status_code} em {url}.")
        local = resp.headers.get("Location", "") if resp.status_code in REDIRECIONAMENTO else ""
        return urljoin(url, local) if local else url

    def _pedir(self, url: str, dados: Mapping[str, object] | None) -> str:
        if not self._regras(url).can_fetch(AGENTE, url):
            raise ProibidoPeloRobots(f"O robots.txt não permite acessar {url}.")
        resp = self._get(url, dados)
        texto = texto_da_resposta(resp)
        final = urlsplit(resp.url.lower())
        if any(s in final.netloc + final.path for s in SINAIS_DE_LOGIN):
            raise BloqueioDoSite(f"O site pediu login ({resp.url}). O robô não faz login.")
        if parece_bloqueio(texto):
            raise BloqueioDoSite(f"O site mostrou um captcha ou verificação de robô em {url}.")
        if not resp.ok:
            raise ErroDeRede(f"O site respondeu com erro {resp.status_code} em {url}.")
        return texto
