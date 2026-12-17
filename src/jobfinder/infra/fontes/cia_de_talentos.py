"""Robô da Cia de Talentos: o "Painel de Vagas" público da página inicial (ciadetalentos.com.br),
programas de estágio e trainee.

Usa o endereço de dados que a própria página inicial chama, sem login (decisão do usuário em 2026-12-17,
a mesma exceção da Gupy): POST em vagas.ciadetalentos.com.br/applicant/rest/applicant/authentication/filter
com {"locale": "pt"}, que devolve todos os processos de uma vez. Não há termos de uso no site e o
robots.txt libera tudo. A lista da plataforma Globe (rest/member/..., pede login) continua proibida; a
inscrição é sempre feita pela pessoa.

Como vem tudo num pedido só, o robô lê a lista uma vez por rodada (no primeiro termo), sem filtro de
cargo: são poucos processos (35 em 2026-12-17) e o filtro e o leitor-vagas decidem. Processos com as
inscrições encerradas ficam de fora.
"""

import json
import re
from collections.abc import Callable, Mapping
from datetime import date, timedelta
from typing import Any

from jobfinder.contratos import Navegador
from jobfinder.dominio.erros import PaginaMudou
from jobfinder.dominio.filtros import SEM_RECORTE, Recorte
from jobfinder.dominio.texto import limpar, normalizar, texto_de_html
from jobfinder.dominio.vaga import Vaga

NOME = "ciadetalentos"
BUSCA = "https://vagas.ciadetalentos.com.br/applicant/rest/applicant/authentication/filter"
DADOS = {"locale": "pt"}

CONTRATO = {
    "estagio superior": "estagio",
    "estagio tecnico": "estagio",
    "ensino medio": "estagio",  # estágio de ensino médio
    "estagio": "estagio",
    "trainee": "trainee",
    "jovem aprendiz": "aprendiz",
    "aprendiz": "aprendiz",
}
_ROTULO = re.compile(r"^(?:localidade|[aá]rea)\s*:\s*", re.IGNORECASE)
_CIDADE_UF = re.compile(r"^(?P<cidade>[^,/|]+?)\s*[-–/]\s*(?P<uf>[A-Z]{2})$")
_DIVERSAS = frozenset({"diversas", "diversos", "varias", "todas", "brasil", ""})


def _texto(valor: object) -> str:
    """Texto do campo; número (o site manda o código e os dias como número) vira texto."""
    if isinstance(valor, int | float) and not isinstance(valor, bool):
        return str(valor)
    texto = limpar(valor if isinstance(valor, str) else None)
    return "" if texto == "None" else texto


def _sem_rotulo(valor: object) -> str:
    return _ROTULO.sub("", _texto(valor))


def _dias(valor: object) -> int | None:
    try:
        return int(_texto(valor))
    except ValueError:
        return None


def _vaga(item: Mapping[str, Any], pagina_busca: str, hoje: date) -> Vaga:
    local = _sem_rotulo(item.get("opportunityLocations"))
    lugar = _CIDADE_UF.match(local)
    area = _sem_rotulo(item.get("opportunityAreas"))
    tipo = _texto(item.get("hiringType"))
    dias = _dias(item.get("countFinishDays"))
    extras = [
        f"Tipo de contratação: {tipo}." if tipo else "",
        f"Local: {local}." if local and normalizar(local) not in _DIVERSAS else "",
        f"Área: {area}." if area and normalizar(area) not in _DIVERSAS else "",
        f"Programa: {_texto(item.get('selectionProcessClassification'))}."
        if _texto(item.get("selectionProcessClassification"))
        else "",
    ]
    return Vaga(
        id=f"{NOME}:{item.get('opportunityId')}",
        fonte=NOME,
        titulo=_texto(item.get("opportunityName")),
        empresa=_texto(item.get("companyName")),
        link=_texto(item.get("opportunityHotsiteUrl")) or _texto(item.get("opportunityInscriptionUrl")),
        pagina_busca=pagina_busca,
        cidade=limpar(lugar.group("cidade")) if lugar else "",
        estado=lugar.group("uf") if lugar else "",
        contrato=CONTRATO.get(normalizar(tipo), tipo),
        prazo=(hoje + timedelta(days=dias)).isoformat() if dias is not None and dias >= 0 else "",
        descricao=" ".join(
            p for p in [*extras, texto_de_html(_texto(item.get("opportunityDescription")))] if p
        ),
    )


def interpretar(resposta: str, pagina_busca: str, hoje: date) -> list[Vaga]:
    """Extrai os processos abertos da resposta (JSON). Função pura (sem rede; a data entra por
    parâmetro): ``countFinishDays`` é quantos dias faltam para as inscrições acabarem (negativo =
    encerradas)."""
    try:
        lista = json.loads(resposta)
    except json.JSONDecodeError as e:
        raise PaginaMudou("O painel de vagas da Cia de Talentos mudou: a resposta não é JSON.") from e
    if not isinstance(lista, list):
        raise PaginaMudou("O painel de vagas da Cia de Talentos mudou: não veio uma lista de vagas.")
    return [
        _vaga(item, pagina_busca, hoje)
        for item in lista
        if isinstance(item, Mapping)
        and _texto(item.get("opportunityId"))
        and (_dias(item.get("countFinishDays")) or 0) >= 0
    ]


class FonteCiaDeTalentos:
    nome = NOME
    filtra_estado = False

    def __init__(self, hoje: Callable[[], date] = date.today) -> None:
        self._hoje = hoje
        self._lida = False  # a lista vem inteira: uma vez por rodada

    def buscar(
        self,
        navegador: Navegador,
        termo: str,
        recorte: Recorte = SEM_RECORTE,
        pagina: int = 1,
    ) -> list[Vaga]:
        if self._lida or pagina > 1:
            return []
        self._lida = True
        return interpretar(navegador.enviar(BUSCA, DADOS), BUSCA, self._hoje())
