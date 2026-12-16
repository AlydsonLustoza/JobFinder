"""Partes fixas do currículo de cada vaga, montadas pelo script (decisão de 2026-12-16).

O redator (IA) escreve só o que muda por vaga, em ``corpo.md``: Objetivo, Resumo, Experiência, Cursos,
Ferramentas e habilidades e, se quiser, Informações adicionais. O script junta a esse texto:
- o cabeçalho: nome e contato do ``perfil.yml`` (formulário), obrigatórios (e-mail e telefone), e o
  aviso de pessoa fictícia, se houver;
- a Formação e os Idiomas copiados do ``curriculo-base.md`` (conferido por ``jf.py conferir-base``);
  se o currículo base não tiver essas seções, usa a escolaridade e os idiomas do ``perfil.yml``.
Assim a IA não reescreve (nem pode errar) nome, contato, formação e idiomas, e gasta menos texto.
"""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from jobfinder.dominio.erros import EntradaInvalida
from jobfinder.dominio.texto import normalizar

TITULO_FORMACAO, TITULO_IDIOMAS = "Formação", "Idiomas"
# Ordem das seções no currículo montado (decisão do usuário, 2026-12-16): Idiomas perto da Formação e
# dos Cursos; Ferramentas e habilidades por último (é onde entram as soft skills e o que a pessoa diz saber
# fazer, sem precisar de comprovação). Seção do redator fora da lista entra antes das habilidades.
_OUTRAS = "*"
ORDEM = (
    "objetivo",
    "resumo",
    "experiencia",
    "formacao",
    "escolaridade",
    "cursos",
    "idiomas",
    "informacoes",
    _OUTRAS,
    "ferramentas",
    "habilidades",
    "competencias",
)
CONTATO_OBRIGATORIO = ("email", "telefone")
_NIVEL_DO_IDIOMA = {
    "basico": "básico",
    "intermediario": "intermediário",
    "avancado": "avançado",
    "fluente": "fluente",
}


@dataclass(frozen=True, slots=True)
class Secao:
    titulo: str
    linhas: tuple[str, ...]  # o conteúdo, sem a linha "## titulo"


def _e_fixa(titulo: str) -> str:
    """ "formacao", "idiomas" ou "" (seção do redator)."""
    nome = normalizar(titulo)
    if nome.startswith("formacao") or nome.startswith("escolaridade"):
        return "formacao"
    return "idiomas" if nome.startswith("idioma") else ""


def separar_secoes(texto: str) -> tuple[list[str], list[Secao]]:
    """(linhas antes da primeira seção "## ", seções). Linhas "# " (nome) ficam no começo."""
    comeco: list[str] = []
    secoes: list[Secao] = []
    titulo, linhas = "", list[str]()
    for linha in texto.splitlines():
        if linha.startswith("## "):
            if titulo:
                secoes.append(Secao(titulo, tuple(linhas)))
            titulo, linhas = linha[3:].strip(), []
        elif titulo:
            linhas.append(linha)
        else:
            comeco.append(linha)
    if titulo:
        secoes.append(Secao(titulo, tuple(linhas)))
    return comeco, secoes


def _limpas(linhas: Sequence[str]) -> list[str]:
    """Sem linhas vazias no começo e no fim."""
    saida = list(linhas)
    while saida and not saida[0].strip():
        saida.pop(0)
    while saida and not saida[-1].strip():
        saida.pop()
    return saida


@dataclass(frozen=True, slots=True)
class PartesFixas:
    cabecalho: tuple[str, ...]
    formacao: Secao | None
    idiomas: Secao | None


def _texto(valor: object) -> str:
    return " ".join(str(valor).split()) if valor not in (None, "") else ""


def _mapa(valor: object) -> Mapping[str, Any]:
    return valor if isinstance(valor, Mapping) else {}


def _cabecalho(perfil: Mapping[str, Any], comeco_da_base: Sequence[str]) -> tuple[str, ...]:
    contato = _mapa(perfil.get("contato"))
    faltam = [c for c in CONTATO_OBRIGATORIO if not _texto(contato.get(c))]
    if faltam:
        nomes = " e ".join("e-mail" if c == "email" else c for c in faltam)
        raise EntradaInvalida(
            f"O currículo precisa de contato: falta {nomes} no perfil.yml (campo contato). "
            "Preencha o formulário e rode: python jf.py preferencias"
        )
    local = _mapa(perfil.get("localizacao"))
    lugar = " - ".join(x for x in (_texto(local.get("cidade")), _texto(local.get("estado"))) if x)
    meios = [lugar, *(_texto(contato.get(c)) for c in ("email", "telefone", "linkedin"))]
    contato_em_linha = " | ".join(m for m in meios if m)
    linhas = [f"# {_texto(perfil.get('nome'))}", *(["", contato_em_linha] if contato_em_linha else [])]
    # aviso de pessoa fictícia de teste (o currículo base começa com ele): vai junto, sempre
    avisos = [x.strip() for x in comeco_da_base if "fictici" in normalizar(x) and not x.startswith("# ")]
    return tuple(linhas + (["", *avisos] if avisos else []))


def _formacao_do_perfil(perfil: Mapping[str, Any]) -> Secao | None:
    e = perfil.get("escolaridade")
    if not isinstance(e, Mapping) or not _texto(e.get("curso")):
        return None
    partes = [f"**{_texto(e.get('curso'))}**", _texto(e.get("instituicao")), _texto(e.get("conclusao"))]
    return Secao(TITULO_FORMACAO, ("", "- " + " - ".join(p for p in partes if p)))


def _idiomas_do_perfil(perfil: Mapping[str, Any]) -> Secao | None:
    itens = [
        f"- {_texto(i.get('idioma'))} - {_NIVEL_DO_IDIOMA.get(str(i.get('nivel')), _texto(i.get('nivel')))}"
        for i in perfil.get("idiomas") or []
        if isinstance(i, Mapping) and _texto(i.get("idioma"))
    ]
    return Secao(TITULO_IDIOMAS, ("", *itens)) if itens else None


def partes_fixas(curriculo_base: str, perfil: Mapping[str, Any]) -> PartesFixas:
    comeco, secoes = separar_secoes(curriculo_base)
    da_base = {_e_fixa(s.titulo): s for s in secoes if _e_fixa(s.titulo)}
    return PartesFixas(
        _cabecalho(perfil, comeco),
        da_base.get("formacao") or _formacao_do_perfil(perfil),
        da_base.get("idiomas") or _idiomas_do_perfil(perfil),
    )


def _posicao(titulo: str) -> int:
    nome = normalizar(titulo)
    return next(
        (i for i, chave in enumerate(ORDEM) if chave != _OUTRAS and nome.startswith(chave)),
        ORDEM.index(_OUTRAS),  # seção desconhecida: antes das habilidades
    )


def montar_curriculo(corpo: str, fixas: PartesFixas) -> str:
    """curriculo.md completo: cabeçalho e as seções do redator e as fixas na ordem de ORDEM.
    Nome, contato, Formação e Idiomas que o redator tenha escrito no corpo são ignorados (vale o fixo)."""
    _, secoes = separar_secoes(corpo)
    do_redator = [s for s in secoes if not _e_fixa(s.titulo)]
    todas = do_redator + [s for s in (fixas.formacao, fixas.idiomas) if s]
    ordenadas = sorted(enumerate(todas), key=lambda par: (_posicao(par[1].titulo), par[0]))
    blocos = ["\n".join(fixas.cabecalho)]
    for _, secao in ordenadas:
        conteudo = _limpas(secao.linhas)
        if conteudo:
            blocos.append("\n".join([f"## {secao.titulo}", "", *conteudo]))
    return "\n\n".join(blocos) + "\n"


# ---- títulos da Experiência (ideia do cv-title-check do career-ops) -------------------------------------

_ANO = re.compile(r"\b(?:19|20)\d{2}\b")
_PALAVRA = re.compile(r"[a-z]{2,}")
# Palavras do período e ligações: mudar só isso não troca cargo nem empresa.
_SEM_PESO = frozenset(
    [
        "jan",
        "fev",
        "mar",
        "abr",
        "mai",
        "jun",
        "jul",
        "ago",
        "set",
        "out",
        "nov",
        "dez",
        "janeiro",
        "fevereiro",
        "marco",
        "abril",
        "maio",
        "junho",
        "julho",
        "agosto",
        "setembro",
        "outubro",
        "novembro",
        "dezembro",
        "atual",
        "ano",
        "anos",
        "mes",
        "meses",
        "atualmente",
        "hoje",
        "momento",
        "presente",
        "ate",
        "de",
        "do",
        "da",
        "dos",
        "das",
        "em",
        "na",
        "no",
        "e",
    ]
)


def _titulos_da_experiencia(texto: str) -> list[str]:
    _, secoes = separar_secoes(texto)
    return [
        linha[4:].strip()
        for s in secoes
        if normalizar(s.titulo).startswith("experiencia")
        for linha in s.linhas
        if linha.startswith("### ")
    ]


def _palavras(titulo: str) -> set[str]:
    return set(_PALAVRA.findall(normalizar(titulo))) - _SEM_PESO


def titulos_trocados(curriculo: str, curriculo_base: str) -> list[tuple[str, str]]:
    """[(título no currículo, título no currículo base)] das experiências cujo cargo ou empresa mudou.
    A experiência é achada no currículo base pelo ano (o título com algum ano em comum e mais palavras
    iguais); mudou se o currículo tem palavra (fora mês, "atual" e ligações) que o título da base não
    tem. Sem ano, ou sem experiência da base com o mesmo ano, não há como comparar: fica para a trava
    contra invenção."""
    da_base = _titulos_da_experiencia(curriculo_base)
    trocados: list[tuple[str, str]] = []
    for titulo in _titulos_da_experiencia(curriculo):
        anos = set(_ANO.findall(titulo))
        palavras = _palavras(titulo)
        candidatos = [b for b in da_base if anos & set(_ANO.findall(b))]
        if not candidatos:
            continue
        parecido = max(candidatos, key=lambda b: len(palavras & _palavras(b)))
        if palavras - _palavras(parecido):
            trocados.append((titulo, parecido))
    return trocados
