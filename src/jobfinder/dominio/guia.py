"""Guia do processo (`jf.py guia`): o que falta fazer para uma pessoa, em ordem, e quem faz cada passo.

Regras puras: o serviço junta o que existe na pasta da pessoa (``Situacao``) e as perguntas sem resposta
(``Pendencias``); aqui só se decide o próximo passo. Também lê as listas de perguntas que outros
arquivos já guardam (análise do perfilador, conferências), para o `jf.py perguntas` fazer no terminal.
"""

import hashlib
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any, Literal

import yaml

from jobfinder.dominio.texto import lista_de_textos, normalizar

Quem = Literal["voce", "script", "ia"]
QUEM_TEXTO: dict[Quem, str] = {
    "voce": "você",
    "script": "script",
    "ia": "IA, no Claude Code",
}
RODADA_PERFILADOR = "setup (perguntas do perfilador)"
RODADA_LACUNAS = "setup (pendências do currículo base)"
RODADAS_DO_REDATOR = 2  # o mesmo limite do /apply: depois, a pessoa decide


@dataclass(frozen=True, slots=True)
class Passo:
    quem: Quem
    texto: str
    comando: str = ""


@dataclass(frozen=True, slots=True)
class Requisito:
    """Requisito incerto: a pessoa ainda não disse se tem."""

    nome: str
    vagas: int
    obrigatorio: bool  # obrigatório em pelo menos uma vaga


@dataclass(frozen=True, slots=True)
class Pendencias:
    """Perguntas que só a pessoa pode responder (o `jf.py perguntas` faz todas no terminal)."""

    perfilador: tuple[tuple[int, str], ...] = ()  # (número, pergunta) do perfilador ainda não feitas
    base: tuple[str, ...] = ()  # dados do currículo base sem origem, ainda sem resposta
    requisitos: tuple[Requisito, ...] = ()
    candidaturas: dict[str, tuple[str, ...]] = field(default_factory=dict)  # dado -> códigos das vagas
    analise: str = ""  # assinatura das perguntas atuais do perfilador (ver ``PerguntasFeitas``)
    lacunas: tuple[str, ...] = ()  # pendências do perfil (o que falta saber), ainda não perguntadas
    linhas: dict[str, str] = field(default_factory=dict)  # dado sem origem -> linha onde aparece

    def total(self) -> int:
        return (
            len(self.perfilador)
            + len(self.base)
            + len(self.requisitos)
            + len(self.candidaturas)
            + len(self.lacunas)
        )


Conferida = Literal["", "desatualizada", "aprovado", "confirmar", "reprovado", "incompleto"]


@dataclass(frozen=True, slots=True)
class EstadoDaCandidatura:
    codigo: str
    tem_textos: bool  # o redator já escreveu (corpo.md ou curriculo.md)
    conferencia: Conferida  # "" = ainda não conferida
    a_confirmar: int  # dados sem origem que a pessoa ainda não respondeu
    tem_docx: bool
    enviada: bool
    dias_sem_resposta: int | None  # None: não enviada ou a empresa já respondeu
    reprovadas: int = 0  # versões do texto já reprovadas (rodadas do redator)


BaseConferida = Literal["", "aprovado", "perguntar", "refazer"]


@dataclass(frozen=True, slots=True)
class Situacao:
    tem_curriculo: bool
    tem_formulario: bool
    tem_perfil: bool
    tem_analise: bool
    tem_curriculo_base: bool
    base: BaseConferida = ""  # conferência do currículo base
    tem_vagas: bool = False
    esperando_leitura: int = 0  # vagas que passaram no filtro e a IA ainda não leu
    boas_sem_candidatura: int = 0
    candidaturas: tuple[EstadoDaCandidatura, ...] = ()
    dias_para_followup: int = 7


_PERGUNTAR = Passo("voce", "responda as perguntas no terminal", "python jf.py perguntas")
_REFAZER_BASE = Passo(
    "ia",
    "o perfilador refaz o currículo base com as respostas (o que ficou sem confirmação sai do texto); "
    "depois rode python jf.py conferir-base",
    "/setup",
)


def _primeiro(regras: Iterable[tuple[bool, Passo]]) -> Passo | None:
    """O passo da primeira regra que vale (as regras ficam em ordem, como uma tabela)."""
    return next((passo for vale, passo in regras if vale), None)


def _setup(s: Situacao, p: Pendencias) -> list[Passo]:
    """O /setup é em sequência: só o primeiro passo que falta (mais o seguinte, quando a pessoa pode
    pular as perguntas e seguir)."""
    if p.base:
        return [_PERGUNTAR, _REFAZER_BASE]
    passo = _primeiro(
        [
            (
                not s.tem_curriculo,
                Passo("voce", "coloque o currículo (PDF, DOCX, MD ou TXT) na pasta entrada/ da pessoa"),
            ),
            (
                not s.tem_formulario,
                Passo(
                    "script",
                    "converta o currículo e gere o formulário",
                    "python jf.py curriculo; python jf.py formulario",
                ),
            ),
            (
                not s.tem_perfil,
                Passo("voce", "responda entrada/formulario.md, salve e rode", "python jf.py preferencias"),
            ),
            (not s.tem_analise, Passo("ia", "o perfilador lê o currículo e aponta lacunas", "/setup")),
            (bool(p.perfilador), _PERGUNTAR),
            (not s.tem_curriculo_base, Passo("ia", "o perfilador escreve o currículo base", "/setup")),
            (
                s.base == "",
                Passo(
                    "script", "confira se o currículo base não inventou nada", "python jf.py conferir-base"
                ),
            ),
            (s.base in ("perguntar", "refazer"), _REFAZER_BASE),
            (bool(p.lacunas), _PERGUNTAR),
        ]
    )
    return [passo] if passo else []


def _candidatura(c: EstadoDaCandidatura, dias: int) -> Passo | None:
    """Uma candidatura, passo a passo. "incompleto" (o português não foi conferido, ex.: sem Java) segue
    para o DOCX: o resto passou, e o aviso fica no conferencia.md."""
    codigo = c.codigo
    com_perguntas = c.a_confirmar > 0 and c.conferencia in ("confirmar", "reprovado")
    conferir = c.conferencia in ("", "desatualizada") or (c.conferencia == "confirmar" and not com_perguntas)
    atrasada = c.dias_sem_resposta is not None and c.dias_sem_resposta > dias
    return _primeiro(
        [
            (
                not c.tem_textos,
                Passo(
                    "ia", f"o redator escreve o currículo e a mensagem da vaga {codigo}", f"/apply {codigo}"
                ),
            ),
            (
                conferir,
                Passo("script", f"confira o texto da vaga {codigo}", f"python jf.py conferir {codigo}"),
            ),
            (com_perguntas, _PERGUNTAR),
            (
                c.conferencia == "reprovado" and c.reprovadas >= RODADAS_DO_REDATOR,
                Passo(
                    "voce",
                    f"a vaga {codigo} continua reprovada depois de {c.reprovadas} rodadas do redator: "
                    "corrija o corpo.md à mão (veja conferencia.md) e confira de novo, ou deixe a vaga",
                    f"python jf.py conferir {codigo}",
                ),
            ),
            (
                c.conferencia == "reprovado",
                Passo(
                    "ia", f"o redator corrige o que conferencia.md aponta (vaga {codigo})", f"/apply {codigo}"
                ),
            ),
            (not c.tem_docx, Passo("script", f"gere o DOCX da vaga {codigo}", f"python jf.py docx {codigo}")),
            (
                not c.enviada,
                Passo(
                    "voce",
                    f"confira o DOCX no Word, envie a candidatura da vaga {codigo} e registre o envio",
                    f"python jf.py enviada {codigo}",
                ),
            ),
            (
                atrasada,
                Passo(
                    "script",
                    f"a vaga {codigo} está sem resposta há {c.dias_sem_resposta} dias: rascunho de follow-up",
                    f"python jf.py followup {codigo}",
                ),
            ),
        ]
    )


def proximos_passos(s: Situacao, p: Pendencias) -> list[Passo]:
    """O que falta fazer, o mais urgente primeiro. Lista vazia: nada pendente."""
    if setup := _setup(s, p):
        return setup
    passos: list[Passo] = []
    if not s.tem_vagas:
        passos.append(Passo("script", "busque vagas para os cargos desejados", "python jf.py buscar"))
    if s.esperando_leitura:
        passos.append(Passo("ia", f"o leitor-vagas lê {s.esperando_leitura} vaga(s) nova(s)", "/triar"))
    if p.requisitos or p.candidaturas:
        passos.append(_PERGUNTAR)
    if s.boas_sem_candidatura:
        passos.append(
            Passo(
                "voce",
                f"{s.boas_sem_candidatura} vaga(s) boa(s) (nota acima de 60) sem candidatura: "
                "escolha quais e prepare",
                "/apply",
            )
        )
    for c in s.candidaturas:
        if (passo := _candidatura(c, s.dias_para_followup)) and passo not in passos:
            passos.append(passo)
    return passos


# ---- listas de perguntas guardadas em outros arquivos ----------------------------------------------

_TITULO = re.compile(r"^#{1,6}\s+(.*)$")
_NUMERADA = re.compile(r"^\s*\*{0,2}(\d+)[.)]\*{0,2}\s+(.+)$")
_ENTRE_ASPAS = re.compile(r'^- "(.+?)"(?: \(|\. Linha:)')
_COM_LINHA = re.compile(r'^- "(.+?)".*?Linha: (.+)$')
_RESPONDIDO = re.compile(r"^- (.+?): (?:sim|não|nao)\b", re.IGNORECASE)


def _linhas_da_secao(texto: str, titulo: str) -> Iterable[str]:
    """Linhas da seção cujo título começa com ``titulo`` (sem acento e sem diferença de maiúsculas)."""
    dentro = False
    alvo = normalizar(titulo)
    for linha in texto.splitlines():
        if achado := _TITULO.match(linha.strip()):
            dentro = normalizar(achado.group(1).strip("* ")).startswith(alvo)
            continue
        if dentro:
            yield linha


def perguntas_da_analise(analise: str) -> list[str]:
    """As perguntas numeradas da seção "Perguntas" de entrada/analise.md (gravada pelo perfilador)."""
    return [
        m.group(2).strip()
        for linha in _linhas_da_secao(analise, "Perguntas")
        if (m := _NUMERADA.match(linha))
    ]


def itens_entre_aspas(texto: str, titulo: str) -> list[str]:
    """Os dados listados como `- "dado" ...` na seção ``titulo`` de uma conferência."""
    return [m.group(1) for linha in _linhas_da_secao(texto, titulo) if (m := _ENTRE_ASPAS.match(linha))]


def linhas_dos_itens(texto: str, titulo: str) -> dict[str, str]:
    """Dado -> a linha do texto onde ele aparece (para a pessoa entender a pergunta)."""
    return {
        m.group(1): m.group(2).strip()
        for linha in _linhas_da_secao(texto, titulo)
        if (m := _COM_LINHA.match(linha))
    }


def ja_respondidos(respostas: str) -> set[str]:
    """Dados e requisitos que a pessoa já respondeu (linhas `- <dado>: sim|não` em respostas.md)."""
    return {normalizar(m.group(1)) for linha in respostas.splitlines() if (m := _RESPONDIDO.match(linha))}


def perfilador_respondido(respostas: str) -> bool:
    return f", {RODADA_PERFILADOR}" in respostas


# ---- perguntas já feitas (entrada/perguntas-feitas.yml, gravado pelo `jf.py perguntas`) ------------


def assinatura_da_analise(perguntas: Iterable[str]) -> str:
    """Identifica a lista de perguntas do perfilador: análise nova = perguntas novas."""
    return hashlib.sha256("\n".join(perguntas).encode("utf-8")).hexdigest()[:12]


@dataclass(frozen=True, slots=True)
class PerguntasFeitas:
    """Perguntas já feitas pelo terminal, respondidas ou puladas (Enter). Pular também conta: a pessoa
    não é perguntada de novo, e o processo segue (o que ficou sem confirmação sai do texto)."""

    analise: str = ""  # assinatura das perguntas do perfilador a que ``perfilador`` se refere
    perfilador: frozenset[int] = frozenset()  # números já feitos
    base_puladas: frozenset[str] = frozenset()  # dados do currículo base pulados (normalizados)
    lacunas: frozenset[str] = frozenset()  # pendências do perfil já perguntadas (normalizadas)

    @classmethod
    def de_dict(cls, dados: Mapping[str, Any] | None) -> "PerguntasFeitas":
        dados = dados or {}
        numeros = dados.get("perfilador")
        return cls(
            analise=str(dados.get("analise") or ""),
            perfilador=frozenset(
                n for n in (numeros if isinstance(numeros, list) else []) if isinstance(n, int)
            ),
            base_puladas=frozenset(normalizar(t) for t in lista_de_textos(dados.get("base_puladas"))),
            lacunas=frozenset(normalizar(t) for t in lista_de_textos(dados.get("lacunas"))),
        )

    def para_texto(self) -> str:
        dados = {
            "analise": self.analise,
            "perfilador": sorted(self.perfilador),
            "base_puladas": sorted(self.base_puladas),
            "lacunas": sorted(self.lacunas),
        }
        cabecalho = "# Gravado por python jf.py perguntas: perguntas já feitas (respondidas ou puladas).\n"
        return cabecalho + yaml.safe_dump(dados, allow_unicode=True, sort_keys=False)


def perfilador_pendentes(
    perguntas: list[str], feitas: PerguntasFeitas, respostas: str
) -> tuple[tuple[int, str], ...]:
    """As perguntas do perfilador que ainda não foram feitas. Respostas dadas pelo chat (bloco da rodada
    em respostas.md, sem registro do terminal) contam como feitas."""
    numeradas = tuple(enumerate(perguntas, start=1))
    if feitas.analise == assinatura_da_analise(perguntas):
        return tuple((n, p) for n, p in numeradas if n not in feitas.perfilador)
    if not feitas.analise and perfilador_respondido(respostas):
        return ()
    return numeradas
