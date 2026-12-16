"""Regras do perfil.yml: valores aceitos, validação e resumo em linguagem simples.

O perfil vem de um arquivo YAML, então chega como dicionário de valores de qualquer tipo.
Toda leitura aqui confere o tipo antes de usar.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from jobfinder.dominio.texto import formatar_reais

# Ordem importa: do menor para o maior.
ESCOLARIDADE: tuple[str, ...] = (
    "fundamental_incompleto", "fundamental", "medio_incompleto", "medio",
    "tecnico", "superior_cursando", "superior", "pos",
)  # fmt: skip
ESCOLARIDADE_TEXTO: dict[str, str] = {
    "fundamental_incompleto": "ensino fundamental incompleto",
    "fundamental": "ensino fundamental completo",
    "medio_incompleto": "ensino médio incompleto",
    "medio": "ensino médio completo",
    "tecnico": "curso técnico",
    "superior_cursando": "faculdade em andamento",
    "superior": "faculdade completa",
    "pos": "pós-graduação",
}
REGIMES: tuple[str, ...] = ("CLT", "PJ", "estagio", "temporario", "aprendiz", "autonomo")
MODALIDADES: tuple[str, ...] = ("remoto", "hibrido", "presencial")
NIVEIS: tuple[str, ...] = ("aprendiz", "estagio", "sem_experiencia", "junior", "pleno", "senior")
NIVEIS_IDIOMA: tuple[str, ...] = ("basico", "intermediario", "avancado", "fluente")
TEXTO: dict[str, str] = {
    "CLT": "CLT (carteira assinada)", "PJ": "PJ (nota fiscal como empresa)", "estagio": "estágio",
    "temporario": "temporário", "aprendiz": "jovem aprendiz", "autonomo": "autônomo",
    "remoto": "remoto (de casa)", "hibrido": "híbrido", "presencial": "presencial",
    "sem_experiencia": "primeiro emprego", "junior": "júnior", "pleno": "pleno", "senior": "sênior",
    "basico": "básico", "intermediario": "intermediário", "avancado": "avançado", "fluente": "fluente",
}  # fmt: skip
LISTAS_SIMPLES: tuple[str, ...] = (
    "cargos_desejados", "cargos_descartados", "palavras_eliminatorias",
    "palavras_chave", "requisitos_que_nao_tem", "pendencias",
)  # fmt: skip

Perfil = Mapping[str, Any]


@dataclass(slots=True)
class Validacao:
    erros: list[str] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.erros


def _dict(valor: object) -> Mapping[str, Any]:
    return valor if isinstance(valor, Mapping) else {}


def _lista(chave: str, valor: object, v: Validacao) -> list[Any]:
    if valor is None:
        return []
    if not isinstance(valor, list):
        v.erros.append(f"'{chave}' precisa ser uma lista.")
        return []
    return valor


def _conferir_valores(valores: list[Any], aceitos: tuple[str, ...], nome: str, v: Validacao) -> None:
    for item in valores:
        if item not in aceitos:
            v.erros.append(f"{nome} desconhecido: {item!r}. Use: {', '.join(aceitos)}.")


def _conferir_pcd(perfil: Perfil, v: Validacao) -> None:
    if perfil.get("vagas_afirmativas") is True and perfil.get("pcd") is not True:
        v.avisos.append("Pediu só vagas afirmativas (para PcD), mas não respondeu que é PcD: confira.")


def _conferir_contato(perfil: Perfil, v: Validacao) -> None:
    """E-mail e telefone são obrigatórios no currículo (decisão de 2026-12-16): sem eles o /apply não
    monta o currículo. No perfil é só aviso, para não travar o setup."""
    contato = _dict(perfil.get("contato"))
    faltam = [
        nome for campo, nome in (("email", "e-mail"), ("telefone", "telefone")) if not contato.get(campo)
    ]
    if faltam:
        v.avisos.append(f"Falta {' e '.join(faltam)} em contato: o currículo não pode ser montado sem eles.")


def validar_perfil(perfil: Perfil) -> Validacao:
    v = Validacao()
    if not perfil.get("nome"):
        v.erros.append("Falta o nome.")
    _conferir_contato(perfil, v)
    _conferir_pcd(perfil, v)
    esc = _dict(perfil.get("escolaridade")).get("nivel")
    if esc not in ESCOLARIDADE:
        v.erros.append(f"escolaridade.nivel inválido ({esc!r}). Use um destes: {', '.join(ESCOLARIDADE)}.")

    pref = _dict(perfil.get("preferencias"))
    regimes = _lista("preferencias.regimes_aceitos", pref.get("regimes_aceitos"), v)
    modal = _lista("preferencias.modalidades_aceitas", pref.get("modalidades_aceitas"), v)
    niveis = _lista("preferencias.niveis", pref.get("niveis"), v)
    if not regimes:
        v.erros.append("Falta pelo menos um tipo de contrato em preferencias.regimes_aceitos.")
    _conferir_valores(regimes, REGIMES, "Tipo de contrato", v)
    if not modal:
        v.erros.append("Falta pelo menos uma modalidade em preferencias.modalidades_aceitas.")
    _conferir_valores(modal, MODALIDADES, "Modalidade", v)
    if {"hibrido", "presencial"} & set(modal) and not pref.get("cidades_aceitas"):
        v.avisos.append("Aceita híbrido ou presencial, mas não há cidades em preferencias.cidades_aceitas.")
    _conferir_valores(niveis, NIVEIS, "Nível", v)

    for i in _lista("idiomas", perfil.get("idiomas"), v):
        if not isinstance(i, Mapping) or not i.get("idioma") or i.get("nivel") not in NIVEIS_IDIOMA:
            v.erros.append(
                f"Idioma mal preenchido: {i!r}. Formato: {{idioma: Inglês, nivel: basico}}; "
                f"níveis: {', '.join(NIVEIS_IDIOMA)}."
            )
    for chave in LISTAS_SIMPLES:
        _lista(chave, perfil.get(chave), v)
    if not perfil.get("cargos_desejados"):
        v.avisos.append("Nenhum cargo desejado: a busca de vagas fica sem direção.")

    sal = perfil.get("salario_minimo")
    if sal is None:
        v.avisos.append("Salário mínimo não informado.")
    elif isinstance(sal, bool) or not isinstance(sal, int | float):
        v.erros.append(f"salario_minimo precisa ser um número (ex.: 2000), não {sal!r}.")
    if "remoto" in modal and not _dict(perfil.get("equipamento")).get("computador"):
        v.avisos.append("Aceita remoto, mas não informou o computador.")
    return v


def cargos_desejados(perfil: Perfil) -> list[str]:
    valor = perfil.get("cargos_desejados")
    return [str(c).strip() for c in valor if str(c).strip()] if isinstance(valor, list) else []


def _juntar(itens: object) -> str:
    if not isinstance(itens, list) or not itens:
        return "(não informado)"
    return ", ".join(TEXTO.get(str(x), str(x)) for x in itens)


def linhas_do_resumo(p: Perfil) -> list[str]:
    """O perfil em linguagem simples, uma informação por linha."""
    pref, loc = _dict(p.get("preferencias")), _dict(p.get("localizacao"))
    esc = _dict(p.get("escolaridade")).get("nivel")
    idiomas = [
        f"{i.get('idioma')} ({TEXTO.get(str(i.get('nivel')), i.get('nivel'))})"
        for i in (p.get("idiomas") or [])
        if isinstance(i, Mapping)
    ]
    sal = p.get("salario_minimo")
    sal_txt = formatar_reais(sal) if isinstance(sal, int | float) and not isinstance(sal, bool) else None
    linhas = [
        f"Pessoa: {p.get('nome')}",
        f"Mora em: {loc.get('cidade') or '?'} - {loc.get('estado') or '?'}",
        f"Escolaridade: {ESCOLARIDADE_TEXTO.get(str(esc), str(esc))}",
        f"Idiomas além do português: {', '.join(idiomas) if idiomas else 'nenhum'}",
        f"Cargos que quer: {_juntar(p.get('cargos_desejados'))}",
        f"Cargos que não quer: {_juntar(p.get('cargos_descartados'))}",
        f"Tipos de contrato aceitos: {_juntar(pref.get('regimes_aceitos'))}",
        f"Modalidades aceitas: {_juntar(pref.get('modalidades_aceitas'))}",
    ]
    if pref.get("cidades_aceitas"):
        linhas.append(f"Cidades para híbrido/presencial: {_juntar(pref.get('cidades_aceitas'))}")
    linhas += [
        f"Nível das vagas: {_juntar(pref.get('niveis'))}",
        f"Salário mínimo: {sal_txt or '(não informado)'}",
        f"Palavras que eliminam a vaga: {_juntar(p.get('palavras_eliminatorias'))}",
        f"Já disse que não sabe: {_juntar(p.get('requisitos_que_nao_tem'))}",
    ]
    if p.get("vagas_afirmativas") is True:
        linhas.append("Vagas: só as abertas a PcD (vagas afirmativas)")
    if p.get("pendencias"):
        linhas.append(f"Pendências: {_juntar(p.get('pendencias'))}")
    return linhas
