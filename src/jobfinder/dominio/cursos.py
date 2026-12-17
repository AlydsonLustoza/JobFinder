"""Cursos de formação: o mesmo curso e a área de cada curso (regra fixa, sem IA).

Quando a vaga pede um curso "e áreas afins/correlatas", o script decide pela classificação oficial do
MEC, a Cine Brasil 2018 do INEP (``cine_brasil.py``), no nível da **área específica** (decisão do
usuário, 2026-12-17): o curso da pessoa está na mesma área específica de um dos cursos pedidos = tem;
todos os cursos pedidos são de outras áreas = não tem (ex.: Biblioteconomia, área 032 Jornalismo e
informação, não é correlata de Ciência da Computação, área 061 TIC, nem de nenhuma engenharia).
Curso que não se acha na Cine Brasil: decide a leitura da IA.

Os nomes chegam normalizados (minúsculas, sem acento), como devolve ``texto.normalizar``.
"""

from collections.abc import Mapping

from jobfinder.dominio.cine_brasil import ROTULOS

_DE_LIGACAO = frozenset({"de", "do", "da", "dos", "das", "em", "e"})

# Nomes comuns em vagas que não são rótulos da Cine Brasil, com as áreas específicas deles.
SINONIMOS: Mapping[str, frozenset[str]] = {
    "ti": frozenset({"061"}),
    "tic": frozenset({"061"}),
    "tecnologia da informacao": frozenset({"061"}),
    "computacao": frozenset({"061"}),
    "informatica": frozenset({"061"}),
    "analise e desenvolvimento de sistemas": frozenset({"061"}),
    "ciencia de dados": frozenset({"061", "054"}),
    "ciencias contabeis": frozenset({"041"}),
    "ciencias economicas": frozenset({"031"}),
    "recursos humanos": frozenset({"041"}),
    "rh": frozenset({"041"}),
    "gestao de recursos humanos": frozenset({"041"}),
    "gestao de rh": frozenset({"041"}),
    "publicidade": frozenset({"041"}),
    "propaganda": frozenset({"041"}),
    "comunicacao": frozenset({"032"}),
    "engenharias": frozenset({"071", "072", "073"}),
    "design digital": frozenset({"021"}),
}

# Rótulos de licenciatura e programas interdisciplinares não entram na busca por palavras: senão
# "psicologia" acharia também "psicologia formação de professor" (área 011 Educação).
_SO_NOME_INTEIRO = ("formacao de professor", "programas interdisciplinares")


def _palavras(curso: str) -> set[str]:
    return {p for p in curso.split() if p not in _DE_LIGACAO}


def mesmo_curso(pedido: str, da_pessoa: str) -> bool:
    """'administracao' e 'administracao de empresas' são o mesmo curso; 'psicologia' e 'administracao' não."""
    a, b = _palavras(pedido), _palavras(da_pessoa)
    return bool(a) and bool(b) and (a <= b or b <= a)


def areas_do_curso(curso: str) -> frozenset[str]:
    """Áreas específicas da Cine Brasil (3 dígitos) do curso; vazio se não se acha o curso.
    Ordem: nome comum (``SINONIMOS``), rótulo igual, depois rótulos com as mesmas palavras."""
    curso = " ".join(curso.replace(",", " ").split())
    if curso in SINONIMOS:
        return SINONIMOS[curso]
    if curso in ROTULOS:
        return frozenset({ROTULOS[curso][:3]})
    return frozenset(
        codigo[:3]
        for rotulo, codigo in ROTULOS.items()
        if not any(t in rotulo for t in _SO_NOME_INTEIRO) and mesmo_curso(rotulo, curso)
    )


def area_correlata(pedidos: list[str], da_pessoa: str) -> bool | None:
    """Para vaga que aceita "áreas afins": True se o curso da pessoa é da mesma área específica de um
    dos cursos pedidos; False se todos os cursos pedidos foram achados e nenhum é da área dela; None se
    algum curso não foi achado na Cine Brasil: aí vale a leitura da IA."""
    minhas = areas_do_curso(da_pessoa)
    areas_pedidas = [areas_do_curso(c) for c in pedidos]
    if minhas and any(minhas & a for a in areas_pedidas):
        return True
    if minhas and areas_pedidas and all(areas_pedidas):
        return False
    return None
