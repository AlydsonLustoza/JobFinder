"""Candidatura a UMA vaga: a pasta, o vaga.md (para o redator ler) e o vaga.json (para os scripts).

O vaga.json guarda tudo o que o `jf.py conferir` precisa saber da vaga (empresa, cargo, palavras-chave
e requisitos), para a conferência não depender da vaga continuar no histórico de busca.
"""

import re
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from typing import Any

from jobfinder.dominio.erros import EntradaInvalida
from jobfinder.dominio.nota import (
    FIM_DO_TEXTO,
    INICIO_DO_TEXTO,
    SITUACOES,
    AvaliacaoIA,
    Nota,
    Saberes,
    Situacao,
    cursos_pedidos,
    e_comportamento,
)
from jobfinder.dominio.texto import gerar_id, normalizar
from jobfinder.dominio.vaga import Vaga

PASTA_CANDIDATURAS = "candidaturas"
TAMANHO_DO_NOME_DA_PASTA = 50
EMPRESAS_SEM_NOME = frozenset({"", "confidencial", "empresa confidencial", "sigiloso", "sigilosa"})

_PARENTESES = re.compile(r"\([^)]*\)")
_SEPARADORES_DO_TITULO = re.compile(r"\s+[-–—|]\s+|,\s*|\s+/\s+")


def cargo_curto(titulo: str) -> str:
    """A parte principal do título, para citar na mensagem
    ("Estágio em RH | Recrutamento - Empresa X (SP)" -> "Estágio em RH")."""
    sem_parenteses = " ".join(_PARENTESES.sub(" ", titulo).split())
    partes = [p.strip() for p in _SEPARADORES_DO_TITULO.split(sem_parenteses) if p.strip()]
    return _sem_caixa_alta(partes[0]) if partes else " ".join(titulo.split())


# Palavras de página de vagas que não fazem parte do nome da empresa ("Cresol Oficial", "Natura Carreiras").
_DA_PAGINA_DE_VAGAS = frozenset(
    [
        "oficial",
        "carreiras",
        "carreira",
        "vagas",
        "talentos",
        "careers",
        "career",
        "jobs",
        "recrutamento",
        "oportunidades",
    ]
)


def nome_da_empresa(pagina: str, titulo: str = "") -> str:
    """Nome da empresa a partir do nome da página de vagas (ex.: Gupy), sem as palavras da página
    ("Cresol Oficial" -> "Cresol"). Se o título da vaga trouxer o nome completo depois de um separador
    ("Analista | Cresol Confederação"), usa esse nome."""
    palavras = pagina.split()
    while len(palavras) > 1 and normalizar(palavras[-1]) in _DA_PAGINA_DE_VAGAS:
        palavras.pop()
    while len(palavras) > 1 and normalizar(palavras[0]) in _DA_PAGINA_DE_VAGAS:
        palavras.pop(0)
    base = " ".join(palavras)
    if not base:
        return pagina.strip()
    alvo = normalizar(base)
    partes = [p.strip() for p in _SEPARADORES_DO_TITULO.split(_PARENTESES.sub(" ", titulo)) if p.strip()]
    for parte in partes[1:]:  # a primeira parte é o cargo
        texto = normalizar(parte)
        if texto.startswith(alvo + " ") and len(parte.split()) <= len(palavras) + 2:
            return " ".join(parte.split())
    return base


_LIGACAO_TEXTO = "de da do das dos e em com na no nas nos para a o"
_LIGACAO = frozenset(_LIGACAO_TEXTO.split())


def _sem_caixa_alta(cargo: str) -> str:
    """Título todo em maiúsculas vira escrita normal ("ATENDENTE DE LOJA" -> "Atendente de loja").
    Palavras curtas que não são de ligação ficam como siglas ("AUXILIAR DE RH" -> "Auxiliar de RH")."""
    letras = [c for c in cargo if c.isalpha()]
    if not letras or not all(c.isupper() for c in letras):
        return cargo
    palavras = [p if len(p) <= 3 and p.lower() not in _LIGACAO else p.lower() for p in cargo.split()]
    texto = " ".join(palavras)
    return texto[:1].upper() + texto[1:]


def empresa_tem_nome(empresa: str) -> bool:
    return " ".join(empresa.lower().split()) not in EMPRESAS_SEM_NOME


def nome_da_pasta(vaga: Vaga, codigo: str) -> str:
    """Nome legível e único: "<empresa>-<cargo>-<código da vaga>"."""
    legivel = gerar_id(f"{vaga.empresa} {cargo_curto(vaga.titulo)}")[:TAMANHO_DO_NOME_DA_PASTA].strip("-")
    return f"{legivel}-{codigo}" if legivel else codigo


@dataclass(frozen=True, slots=True)
class RequisitoDaVaga:
    nome: str
    obrigatorio: bool
    situacao: Situacao
    comportamento: bool = False  # soft skill: não precisa de comprovação


@dataclass(frozen=True, slots=True)
class DadosDaCandidatura:
    codigo: str  # nome do arquivo da vaga (ex.: gupy-3f2a9c1b0d)
    pasta: str  # nome da pasta em candidaturas/
    vaga: Vaga
    nota: str
    alertas: tuple[str, ...]
    cargo_curto: str
    palavra_principal: str  # "" se a vaga não pede nada que a pessoa tem
    outras_palavras: tuple[str, ...]
    requisitos: tuple[RequisitoDaVaga, ...]
    preparada_em: str

    def para_dict(self) -> dict[str, Any]:
        dados = asdict(self)
        dados["vaga"] = self.vaga.para_dict()
        return dados

    @property
    def incertos(self) -> tuple[str, ...]:
        """Requisitos que a pessoa não confirmou ter: se aparecerem no texto, viram pergunta."""
        return tuple(r.nome for r in self.requisitos if r.situacao == "incerto")

    @property
    def nao_tem(self) -> tuple[str, ...]:
        return tuple(r.nome for r in self.requisitos if r.situacao == "nao_tem")

    @property
    def comportamentos(self) -> tuple[str, ...]:
        """Soft skills da vaga que contam como "tem": podem entrar no texto sem outra origem."""
        return tuple(r.nome for r in self.requisitos if r.comportamento and r.situacao == "tem")


def _textos(valor: object) -> tuple[str, ...]:
    return tuple(str(v) for v in valor) if isinstance(valor, list) else ()


def _requisito(dados: Mapping[str, Any]) -> RequisitoDaVaga:
    situacao = next((s for s in SITUACOES if s == dados["situacao"]), None)
    if situacao is None:
        raise ValueError(f"situação desconhecida: {dados['situacao']!r}")
    nome = str(dados["nome"])
    marcado = dados.get("comportamento") is True
    return RequisitoDaVaga(nome, dados["obrigatorio"] is True, situacao, e_comportamento(nome, marcado))


def ler_dados(dados: object, origem: str) -> DadosDaCandidatura:
    """Lê o vaga.json gravado pelo `jf.py preparar`."""
    if not isinstance(dados, Mapping) or not isinstance(dados.get("vaga"), Mapping):
        raise EntradaInvalida(f"{origem} está com o formato errado. Rode de novo: python jf.py preparar")
    try:
        requisitos = tuple(_requisito(r) for r in dados.get("requisitos") or [])
        return DadosDaCandidatura(
            codigo=str(dados["codigo"]),
            pasta=str(dados["pasta"]),
            vaga=Vaga.de_dict(dados["vaga"]),
            nota=str(dados.get("nota") or ""),
            alertas=_textos(dados.get("alertas")),
            cargo_curto=str(dados["cargo_curto"]),
            palavra_principal=str(dados.get("palavra_principal") or ""),
            outras_palavras=_textos(dados.get("outras_palavras")),
            requisitos=requisitos,
            preparada_em=str(dados.get("preparada_em") or ""),
        )
    except (KeyError, TypeError, ValueError) as e:
        raise EntradaInvalida(
            f"{origem} está com o formato errado ({e}). Rode de novo: python jf.py preparar"
        ) from e


def palavras_chave(requisitos: Sequence[RequisitoDaVaga]) -> tuple[str, tuple[str, ...]]:
    """(principal, outras): requisitos da vaga que a pessoa tem. A principal é o primeiro obrigatório
    (ou, se não houver, o primeiro desejável); o currículo precisa citá-la com as mesmas palavras.
    Curso pedido ("Graduação em X, Y ou afins") não entra: a Formação, que o script monta, já mostra o
    curso da pessoa, e copiar a frase da vaga diria cursos que ela não fez."""
    tem = [r for r in requisitos if r.situacao == "tem" and not e_curso(r.nome)]
    if not tem:
        return "", ()
    principal = next((r for r in tem if r.obrigatorio), tem[0])
    return principal.nome, tuple(r.nome for r in tem if r is not principal)


def e_curso(requisito: str) -> bool:
    return bool(cursos_pedidos(requisito)[0])


def montar_dados(
    codigo: str, nota: Nota, ia: AvaliacaoIA, saberes: Saberes, preparada_em: str
) -> DadosDaCandidatura:
    requisitos = tuple(
        RequisitoDaVaga(r.nome, r.obrigatorio, saberes.situacao(r), r.comportamento) for r in ia.requisitos
    )
    principal, outras = palavras_chave(requisitos)
    return DadosDaCandidatura(
        codigo=codigo,
        pasta=nome_da_pasta(nota.vaga, codigo),
        vaga=nota.vaga,
        nota="" if nota.valor is None else str(nota.valor),
        alertas=nota.alertas,
        cargo_curto=cargo_curto(nota.vaga.titulo),
        palavra_principal=principal,
        outras_palavras=outras,
        requisitos=requisitos,
        preparada_em=preparada_em,
    )


_CURSO_NA_FORMACAO = " (curso: já aparece na Formação, que o script monta; não copie esta frase da vaga)"
_SITUACAO_TEXTO = {"tem": "a pessoa tem", "nao_tem": "a pessoa NÃO tem", "incerto": "não confirmado"}


def texto_da_vaga(dados: DadosDaCandidatura) -> str:
    """O vaga.md: o que o redator precisa saber da vaga, com a descrição marcada como dado externo."""
    v = dados.vaga
    lugar = "-".join(x for x in (v.cidade, v.estado) if x) or "não informado"
    empresa = v.empresa if empresa_tem_nome(v.empresa) else f"{v.empresa or 'não informada'} (sem nome real)"
    linhas = [
        f"# Candidatura: {v.titulo}",
        "",
        f"Gerado por `python jf.py preparar` em {dados.preparada_em}. Não edite: rode o comando de novo.",
        "",
        "## Dados da vaga",
        "",
        f"- código: {dados.codigo}",
        f"- cargo (como no site): {v.titulo}",
        f"- **cargo para citar na mensagem:** {dados.cargo_curto}",
        f"- **empresa:** {empresa}",
        f"- local: {lugar}",
        f"- modalidade: {v.modalidade or 'não informada'}",
        f"- contrato: {v.contrato or 'não informado'}",
        f"- salário: {v.salario or 'não informado'}",
        f"- nota: {dados.nota + ' de 100' if dados.nota else 'sem nota'}",
        f"- fonte: {v.fonte}, coletada em {v.coletada_em[:10] or 'data não registrada'}",
        f"- link: {v.link}",
    ]
    if dados.alertas:
        linhas += ["", "## Alertas (para a pessoa conferir)", "", *(f"- {a}" for a in dados.alertas)]
    linhas += ["", "## Palavras-chave da vaga que a pessoa tem", ""]
    if dados.palavra_principal:
        linhas.append(
            f"- **principal (citar no currículo com estas palavras; o nível é o da pessoa):** "
            f"{dados.palavra_principal}"
        )
        linhas += [f"- {p}" for p in dados.outras_palavras]
    else:
        linhas.append(
            "- nenhuma: a vaga não pede nada que já esteja confirmado no currículo ou nas respostas"
        )
    if dados.requisitos:
        linhas += ["", "## Requisitos da vaga (leitura da IA + respostas da pessoa)", ""]
        linhas += [
            f"- {r.nome} ({'obrigatório' if r.obrigatorio else 'desejável'}): {_SITUACAO_TEXTO[r.situacao]}"
            + (" (soft skill: não precisa de comprovação)" if r.comportamento and r.situacao == "tem" else "")
            + (_CURSO_NA_FORMACAO if r.situacao == "tem" and e_curso(r.nome) else "")
            for r in dados.requisitos
        ]
    descricao = v.descricao.replace(INICIO_DO_TEXTO, "").replace(FIM_DO_TEXTO, "").strip()
    linhas += ["", "## Descrição", "", INICIO_DO_TEXTO, descricao or "(sem descrição)", FIM_DO_TEXTO, ""]
    return "\n".join(linhas)


# ---- currículo geral (sem vaga) -------------------------------------------------------------------------

# Um currículo com tudo o que a pessoa tem, sem vaga (decisão do usuário, 2026-12-17). Fica em
# candidaturas/geral/ para passar pela mesma conferência e pelo mesmo DOCX, mas não é candidatura: não
# entra no acompanhamento nem no guia, e a conferência não cobra empresa e cargo na mensagem.
CODIGO_GERAL = "geral"


def e_geral(dados: DadosDaCandidatura) -> bool:
    return dados.codigo == CODIGO_GERAL


def dados_do_geral(cargos: Sequence[str], preparada_em: str) -> DadosDaCandidatura:
    """Os dados do currículo geral: os cargos desejados ficam no título (podem ir para o Objetivo)."""
    titulo = "Currículo geral" + (f": {', '.join(cargos)}" if cargos else "")
    vaga = Vaga(
        id=f"{CODIGO_GERAL}:{CODIGO_GERAL}",
        fonte=CODIGO_GERAL,
        titulo=titulo,
        empresa="",
        link="",
        pagina_busca="",
    )
    return DadosDaCandidatura(
        codigo=CODIGO_GERAL,
        pasta=CODIGO_GERAL,
        vaga=vaga,
        nota="",
        alertas=(),
        cargo_curto="",
        palavra_principal="",
        outras_palavras=(),
        requisitos=(),
        preparada_em=preparada_em,
    )


def texto_do_geral(cargos: Sequence[str], preparada_em: str) -> str:
    """O vaga.md do currículo geral (para o redator)."""
    lista = [f"- {c}" for c in cargos] or ["- (o perfil não tem cargos desejados)"]
    return "\n".join(
        [
            "# Currículo geral (sem vaga)",
            "",
            f"Gerado por `python jf.py geral` em {preparada_em}. Não edite: rode o comando de novo.",
            "",
            'Não há vaga, empresa nem palavra-chave: siga a seção "Currículo geral" das instruções do '
            "redator.",
            "",
            "## Cargos desejados (do perfil; podem ir para o Objetivo)",
            "",
            *lista,
            "",
        ]
    )
