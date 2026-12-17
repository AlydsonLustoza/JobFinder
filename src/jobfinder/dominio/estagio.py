"""Nível do estágio: médio, técnico ou superior (decisão do usuário, 2026-12-17; regra fixa, sem IA).

Estágio é para quem está estudando naquele nível (Lei 11.788/2008): estágio de nível médio é para quem
cursa o ensino médio, de nível técnico para quem cursa um curso técnico, de nível superior para quem
está na faculdade. Por isso a regra comum da escolaridade ("nível igual ou maior atende") não vale aqui:
quem está na faculdade não faz estágio de nível médio.

O nível vem do texto da vaga (título e descrição; os robôs do CIEE e da Cia de Talentos escrevem o
nível de ensino na descrição). Vaga sem nível escrito, ou com mais de um nível aceito, fica para a IA.
"""

import re
from collections.abc import Mapping
from typing import Any

from jobfinder.dominio.texto import normalizar
from jobfinder.dominio.vaga import Vaga

NIVEIS_DE_ESTAGIO: tuple[str, ...] = ("medio", "tecnico", "superior")
TEXTO: dict[str, str] = {"medio": "nível médio", "tecnico": "nível técnico", "superior": "nível superior"}

# Escolaridade do perfil -> nível de estágio que a pessoa pode fazer (o que ela está cursando).
# "tecnico" no perfil é "curso técnico": pode estar cursando. Quem já terminou o que estudava (médio
# completo, faculdade completa, pós) não tem nível de estágio claro: a regra não se aplica.
ESTUDO_DO_PERFIL: dict[str, str] = {
    "medio_incompleto": "medio",
    "tecnico": "tecnico",
    "superior_cursando": "superior",
}

_ESTAGIO = r"estagi\w*(?:\s+(?:de|do|da|para|em|no|na))?"
_ESTUDANTE = r"(?:cursando|estudantes?|alunos?|matriculad[oa]s?)(?:\s+(?:o|a|um|uma|de|do|da|no|na|em))*"
# "médio completo" é escolaridade concluída, não o nível do estágio
_NIVEL = r"(?:(?:nivel|ensino|educacao|curso)\s+)?(?:de\s+)?(medio|tecnico|superior)(?!\s+(?:complet|conclu))"
# "estágio de nível médio", "estudantes de ensino médio, técnico ou superior": todos os níveis da lista
_LISTA = re.compile(
    rf"\b(?:{_ESTAGIO}|{_ESTUDANTE})\s+{_NIVEL}(?:\s*(?:,|/|\be\b|\bou\b)\s*(?:o\s+|a\s+)?{_NIVEL})*\b"
)
_PALAVRA_DE_NIVEL = re.compile(r"\b(medio|tecnico|superior)\b")
# Outros jeitos de dizer o nível (os robôs do CIEE e da Cia de Talentos escrevem os dois primeiros).
_FRASES: dict[str, re.Pattern[str]] = {
    "medio": re.compile(r"\b(?:nivel de ensino: ensino medio|tipo de contratacao: ensino medio)\b"),
    "tecnico": re.compile(r"\b(?:nivel de ensino: ensino tecnico|tipo de contratacao: estagio tecnico)\b"),
    "superior": re.compile(
        r"\b(?:nivel de ensino: educacao superior|tipo de contratacao: estagio superior"
        r"|(?:cursando|estudantes? de|alunos? de)\s+(?:a\s+|uma\s+)?(?:graduacao|faculdade|bacharelado"
        r"|licenciatura|tecnologo)|graduand[oa]s?|universitari[oa]s?)\b"
    ),
}


def e_estagio(vaga: Vaga) -> bool:
    return vaga.contrato in {"estagio", "estagio_de_ferias"} or "estagi" in normalizar(vaga.titulo)


def niveis_do_estagio(vaga: Vaga) -> frozenset[str]:
    """Níveis de ensino que o estágio aceita, pelo texto da vaga (vazio = não diz, ou não é estágio)."""
    if not e_estagio(vaga):
        return frozenset()
    texto = normalizar(f"{vaga.titulo} | {vaga.descricao}")  # título e descrição não se emendam
    niveis = {n for m in _LISTA.finditer(texto) for n in _PALAVRA_DE_NIVEL.findall(m.group(0))}
    return frozenset(niveis | {n for n, padrao in _FRASES.items() if padrao.search(texto)})


def estudo_do_perfil(perfil: Mapping[str, Any]) -> str:
    """Nível de estágio que a pessoa pode fazer ('' = não dá para saber pelo perfil)."""
    escolaridade = perfil.get("escolaridade")
    nivel = escolaridade.get("nivel") if isinstance(escolaridade, Mapping) else None
    return ESTUDO_DO_PERFIL.get(nivel, "") if isinstance(nivel, str) else ""


def motivo_de_descarte(vaga: Vaga, estudo: str) -> str | None:
    """Estágio de outro nível que o da pessoa: o motivo do descarte. Sem nível na vaga, ou pessoa sem
    nível de estudo claro: None (fica para a IA)."""
    niveis = niveis_do_estagio(vaga)
    if not estudo or not niveis or estudo in niveis:
        return None
    pedidos = " ou ".join(TEXTO[n] for n in NIVEIS_DE_ESTAGIO if n in niveis)
    return f"estágio de {pedidos}, e a pessoa está no {TEXTO[estudo]}"


# "Semestre: a partir do 7º" (escrito pelo robô do CIEE), "a partir do 5º semestre", "cursando a partir do
# 3º período", "do 4º ao 8º semestre"
_SEMESTRE = re.compile(
    r"\b(?:semestre:\s*a partir do\s*(\d{1,2})\s*[ºo°]?"
    r"|a partir do\s*(\d{1,2})\s*[ºo°]?\s*(?:semestre|periodo)"
    r"|do\s*(\d{1,2})\s*[ºo°]?\s*ao\s*\d{1,2}\s*[ºo°]?\s*(?:semestre|periodo))"
)


def semestre_minimo(vaga: Vaga) -> int | None:
    """Semestre (ou período) mínimo que o estágio pede, pelo texto; None se não diz ou não é estágio."""
    if not e_estagio(vaga):
        return None
    achado = _SEMESTRE.search(normalizar(f"{vaga.titulo} | {vaga.descricao}"))
    numero = next((g for g in achado.groups() if g), None) if achado else None
    return int(numero) if numero and int(numero) > 1 else None


def alerta_de_semestre(vaga: Vaga) -> str | None:
    """Só uma observação (decisão do usuário, 2026-12-17): o perfil não guarda o semestre da pessoa,
    então a vaga não é descartada nem perguntada por isso."""
    minimo = semestre_minimo(vaga)
    return f"pede a partir do {minimo}º semestre: confira em que semestre a pessoa está" if minimo else None
