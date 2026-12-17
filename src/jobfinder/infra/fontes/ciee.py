"""Robô do CIEE: a Vitrine de Vagas pública (portal.ciee.org.br/quero-uma-vaga/), estágio e aprendiz.

Usa o endereço de dados que a própria vitrine chama, sem login (decisão do usuário em 2026-12-17, a
mesma exceção da Gupy): api.ciee.org.br/vagas/vitrine-vaga/publicadas, filtrado pelo código IBGE da
cidade (codigoMunicipio, achado em api.ciee.org.br/core/city/search) e pelo tipo de vaga (ESTAGIO,
APRENDIZ). Não há termos de uso (o rodapé leva à política de privacidade, que não fala de robôs) e o
robots.txt do portal não tem regras. A lista completa da área logada (web.ciee.org.br) continua proibida.

A vitrine não busca por cargo nem diz a modalidade: o robô traz as vagas das cidades aceitas uma vez por
rodada (no primeiro termo), e o filtro e o leitor-vagas decidem pelo texto.
"""

import json
from collections.abc import Mapping, Sequence
from typing import Any
from urllib.parse import quote

from jobfinder.contratos import Navegador
from jobfinder.dominio.erros import PaginaMudou
from jobfinder.dominio.filtros import SEM_RECORTE, Recorte
from jobfinder.dominio.texto import limpar, normalizar, uf
from jobfinder.dominio.vaga import Vaga

NOME = "ciee"
API = "https://api.ciee.org.br"
BUSCA = API + "/vagas/vitrine-vaga/publicadas?page={pagina}&size={tamanho}&sort=codigoVaga,desc"
CIDADES = API + "/core/city/search?filter={nome}"
LINK = "https://portal.ciee.org.br/quero-uma-vaga/?codigoVaga={codigo}"
POR_PAGINA = 100

TIPO = {"ESTAGIO": "estagio", "APRENDIZ": "aprendiz"}
_TIPO_DO_REGIME = {nosso: deles for deles, nosso in TIPO.items()}
TIPO_TEXTO = {"ESTAGIO": "Estágio", "APRENDIZ": "Jovem aprendiz"}
NIVEL_ESCOLAR = {
    "SU": "educação superior",
    "TE": "ensino técnico",
    "EM": "ensino médio",
    "T": "ensino técnico",
    "EF": "ensino fundamental",
}


def _texto(valor: object) -> str:
    return limpar(valor if isinstance(valor, str) else None)


def _reais(valor: object) -> str:
    if isinstance(valor, bool) or not isinstance(valor, int | float) or valor <= 0:
        return ""
    inteiro, centavos = f"{valor:.2f}".split(".")
    return f"R$ {int(inteiro):,}".replace(",", ".") + f",{centavos}"


def _descricao(item: Mapping[str, Any], local: Mapping[str, Any]) -> str:
    tipo = _texto(item.get("tipoVaga"))
    linhas = [f"Tipo de vaga: {TIPO_TEXTO.get(tipo, tipo)}."]
    if area := _texto(item.get("areaProfissional")) or _texto(item.get("areaAtuacao")):
        linhas.append(f"Área profissional: {area.rstrip('.')}.")
    if ramo := _texto(item.get("descricao")):
        linhas.append(f"Ramo da empresa: {ramo}.")
    nivel = _texto(item.get("nivelEscolar"))
    if nivel:
        linhas.append(f"Nível de ensino: {NIVEL_ESCOLAR.get(nivel, nivel)}.")
    requisitos = item.get("requisitos")
    if isinstance(requisitos, Mapping):
        de, ate = requisitos.get("semestreInicio"), requisitos.get("semestreFinal")
        if isinstance(de, int) and de > 0:
            linhas.append(
                f"Semestre: a partir do {de}º" + (f" (até o {ate}º)." if isinstance(ate, int) else ".")
            )
    if bolsa := _reais(item.get("bolsaAuxilio")) or _reais(item.get("salario")):
        linhas.append(f"Bolsa-auxílio: {bolsa} ({_texto(item.get('tipoAuxilioBolsa')).lower() or 'mensal'}).")
    entrada, saida = _texto(item.get("horarioEntrada"))[:5], _texto(item.get("horarioSaida"))[:5]
    if entrada and saida:
        combinar = " (a combinar)" if _texto(item.get("tipoHorario")) == "A_COMBINAR" else ""
        linhas.append(f"Horário: {entrada} às {saida}{combinar}.")
    beneficios = [_texto(b.get("beneficio")) for b in item.get("beneficios") or [] if isinstance(b, Mapping)]
    if beneficios := [b for b in beneficios if b]:
        linhas.append(f"Benefícios: {', '.join(beneficios)}.")
    if bairro := _texto(local.get("bairro")):
        linhas.append(f"Bairro: {bairro}.")
    atividades = [_texto(a) for a in item.get("atividades") or [] if isinstance(a, str) and a.strip()]
    if atividades:
        linhas.append("Atividades: " + "; ".join(atividades) + ".")
    return " ".join(linhas)


def _vaga(item: Mapping[str, Any], pagina_busca: str) -> Vaga:
    tipo = _texto(item.get("tipoVaga"))
    bruto = item.get("local")
    local: Mapping[str, Any] = bruto if isinstance(bruto, Mapping) else {}
    area = _texto(item.get("areaProfissional")) or _texto(item.get("areaAtuacao"))
    titulo = TIPO_TEXTO.get(tipo, tipo.capitalize() or "Vaga") + (f" - {area}" if area else "")
    return Vaga(
        id=f"ciee:{item.get('codigoVaga')}",
        fonte=NOME,
        titulo=titulo,
        empresa=_texto(item.get("nomeEmpresa")),
        link=LINK.format(codigo=item.get("codigoVaga")),
        pagina_busca=pagina_busca,
        cidade=_texto(local.get("cidade")),
        estado=uf(_texto(local.get("uf"))),
        contrato=TIPO.get(tipo, tipo.lower()),
        salario=_reais(item.get("bolsaAuxilio")) or _reais(item.get("salario")),
        descricao=_descricao(item, local),
    )


def endereco(codigo_cidade: int, tipo: str = "", pagina: int = 1) -> str:
    """Busca de uma cidade (código IBGE), com o tipo de vaga (ESTAGIO, APRENDIZ; '' = os dois)."""
    return (
        BUSCA.format(pagina=pagina - 1, tamanho=POR_PAGINA)
        + f"&codigoMunicipio={codigo_cidade}"
        + (f"&tipoVaga={tipo}" if tipo else "")
    )


def interpretar(resposta: str, pagina_busca: str) -> list[Vaga]:
    """Extrai as vagas da resposta (JSON) da vitrine. Função pura (sem rede)."""
    try:
        lista = json.loads(resposta)["content"]
    except (json.JSONDecodeError, KeyError, TypeError) as e:
        raise PaginaMudou("A vitrine do CIEE mudou: a resposta não traz a lista de vagas (content).") from e
    if not isinstance(lista, list):
        raise PaginaMudou("A vitrine do CIEE mudou: a lista de vagas veio num formato inesperado.")
    return [
        _vaga(item, pagina_busca)
        for item in lista
        if isinstance(item, Mapping) and item.get("codigoVaga") not in (None, "")
    ]


def codigo_da_cidade(resposta: str, cidade: str, sigla: str) -> int | None:
    """Código IBGE da cidade (nome normalizado) no estado (sigla), na resposta da busca de cidades do
    CIEE. Função pura. None se a cidade não aparece."""
    try:
        lista = json.loads(resposta)["content"]
    except (json.JSONDecodeError, KeyError, TypeError) as e:
        raise PaginaMudou("A busca de cidades do CIEE mudou: a resposta não traz a lista (content).") from e
    for item in lista if isinstance(lista, list) else []:
        if not isinstance(item, Mapping):
            continue
        estado = item.get("state")
        sigla_dela = _texto(estado.get("initials")) if isinstance(estado, Mapping) else ""
        codigo = item.get("cityCode") or item.get("id")
        if (
            normalizar(_texto(item.get("cityName"))) == cidade
            and sigla_dela.upper() == sigla.upper()
            and isinstance(codigo, int)
        ):
            return codigo
    return None


def tipos_da_busca(regimes: frozenset[str]) -> Sequence[str] | None:
    """Tipos de vaga a pedir: '' (os dois) se a pessoa aceita estágio e aprendiz ou não informou; None se
    não aceita nenhum dos dois (o CIEE só tem esses)."""
    aceitos = sorted(_TIPO_DO_REGIME[r] for r in regimes if r in _TIPO_DO_REGIME)
    if not regimes or len(aceitos) == len(_TIPO_DO_REGIME):
        return ("",)
    return aceitos or None


class FonteCiee:
    nome = NOME
    filtra_estado = True

    def __init__(self) -> None:
        self._codigos: dict[tuple[str, str], int | None] = {}
        self._lidas: set[str] = set()  # cada busca uma vez por rodada (a vitrine ignora o cargo)
        self._acabou: set[tuple[int, str]] = set()  # cidade e tipo cuja última página já veio

    def _codigo(self, navegador: Navegador, cidade: str, sigla: str) -> int | None:
        if (cidade, sigla) not in self._codigos:
            resposta = navegador.pegar(CIDADES.format(nome=quote(cidade)))
            self._codigos[(cidade, sigla)] = codigo_da_cidade(resposta, cidade, sigla)
        return self._codigos[(cidade, sigla)]

    def buscar(
        self,
        navegador: Navegador,
        termo: str,
        recorte: Recorte = SEM_RECORTE,
        pagina: int = 1,
    ) -> list[Vaga]:
        """Vagas das cidades aceitas no estado do recorte. Recorte sem cidades (busca remota ou sem
        lugar): nada, porque a vitrine não diz a modalidade e a busca é por cidade."""
        sigla = uf(recorte.estado)
        tipos = tipos_da_busca(recorte.regimes)
        if not recorte.cidades or len(sigla) != 2 or tipos is None:
            return []
        vagas: list[Vaga] = []
        for cidade in recorte.cidades:
            codigo = self._codigo(navegador, cidade, sigla)
            if codigo is None:
                continue
            for tipo in tipos:
                url = endereco(codigo, tipo, pagina)
                if url in self._lidas or (codigo, tipo) in self._acabou:
                    continue
                self._lidas.add(url)
                lidas = interpretar(navegador.pegar(url), url)
                if len(lidas) < POR_PAGINA:
                    self._acabou.add((codigo, tipo))
                vagas.extend(lidas)
        return vagas
