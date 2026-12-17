"""Checagens fixas do currículo e da mensagem de uma candidatura (seção 8.2 do plano) e o conferencia.md.

Reprovam o texto: algo que a pessoa disse não ter; mensagem sem a empresa ou sem o
cargo; falta a palavra-chave principal da vaga (que a pessoa tem); erro de português;
cargo ou empresa de uma experiência diferente do currículo base.
Dado sem origem não reprova nem é tratado como mentira: vira pergunta ("confirmar").
"""

import hashlib
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field, replace
from typing import Literal

from jobfinder.dominio.candidatura import DadosDaCandidatura, e_geral, empresa_tem_nome
from jobfinder.dominio.curriculo_fixo import titulos_trocados
from jobfinder.dominio.curriculo_md import ler_markdown
from jobfinder.dominio.origem import Achado, Origens, Vocabulario, conferir_origem
from jobfinder.dominio.texto import normalizar, sem_acento, separar_nivel, tem_frase

SituacaoConferencia = Literal["aprovado", "confirmar", "reprovado", "incompleto"]
PALAVRAS_DA_MENSAGEM = 200
SECOES_COM_DADOS_DA_VAGA = ("Objetivo",)  # no currículo, só aqui podem aparecer a empresa e o cargo da vaga
# Regras do LanguageTool que não fazem sentido em currículo (listas sem ponto final, espaços de leiaute,
# "São Paulo - SP" no contato).
REGRAS_IGNORADAS = frozenset({"WHITESPACE_RULE", "PUNCTUATION_PARAGRAPH_END", "DOUBLE_PUNCTUATION"})
PREFIXOS_IGNORADOS = ("SEPARADORES_DE_ESTADOS_BRASILEIROS",)
CATEGORIA_ORTOGRAFIA = "TYPOS"
# Só estas categorias são erro de português (reprovam). As outras (estilo, repetição...) viram aviso.
CATEGORIAS_DE_ERRO = frozenset(
    {"TYPOS", "GRAMMAR", "PUNCTUATION", "TYPOGRAPHY", "CONFUSED_WORDS", "CASING", "SEMANTICS"}
)


@dataclass(frozen=True, slots=True)
class ProblemaPortugues:
    regra: str
    categoria: str
    mensagem: str
    trecho: str  # o pedaço do texto com o problema
    sugestoes: tuple[str, ...] = ()
    onde: str = ""  # "currículo" ou "mensagem"


@dataclass(slots=True)
class Conferencia:
    dados: DadosDaCandidatura
    achados: list[Achado]
    tem_nome: bool  # o currículo começa com "# Nome"
    empresa_na_mensagem: bool | None  # None: a vaga não diz o nome da empresa
    cargo_na_mensagem: bool
    tem_principal: bool
    faltam_outras: tuple[str, ...]
    palavras_da_mensagem: int
    portugues: list[ProblemaPortugues] = field(default_factory=list)  # erros (reprovam)
    sugestoes: list[ProblemaPortugues] = field(default_factory=list)  # estilo (só aviso)
    portugues_erro: str = ""  # vazio = o corretor rodou
    assinatura: str = ""
    corrigidos: tuple[str, ...] = ()  # acentos corrigidos pelo script ("experiencia -> experiência")
    titulos_trocados: tuple[tuple[str, str], ...] = ()  # (no currículo, no currículo base)
    reprovadas: int = 0  # versões diferentes do texto já reprovadas (rodadas do redator)

    def do_tipo(self, tipo: str) -> list[Achado]:
        return [a for a in self.achados if a.tipo == tipo]

    @property
    def reprovacoes(self) -> list[str]:
        motivos = [
            f'"{a.item}" ({a.onde}): a pessoa disse que não tem. Tire do texto. Linha: {a.linha}'
            for a in self.do_tipo("negado")
        ]
        if not self.tem_nome:
            motivos.append('o currículo precisa começar com o nome da pessoa ("# Nome")')
        if self.empresa_na_mensagem is False:
            motivos.append(f'a mensagem não cita a empresa: "{self.dados.vaga.empresa}"')
        if not self.cargo_na_mensagem:
            motivos.append(f'a mensagem não cita o cargo com estas palavras: "{self.dados.cargo_curto}"')
        if self.dados.palavra_principal and not self.tem_principal:
            motivos.append(
                f'falta a palavra-chave principal da vaga no currículo: "{self.dados.palavra_principal}" '
                "(a pessoa tem; cite com estas palavras, com o nível real da pessoa)"
            )
        motivos += [
            f'a experiência "{atual}" não bate com o currículo base ("{base}"): copie o título '
            "(cargo, empresa e período) como está no currículo base"
            for atual, base in self.titulos_trocados
        ]
        motivos += [f"português {_problema(p)}" for p in self.portugues]
        return motivos

    @property
    def situacao(self) -> SituacaoConferencia:
        if self.reprovacoes:
            return "reprovado"
        if self.do_tipo("confirmar"):
            return "confirmar"
        if self.portugues_erro:
            return "incompleto"
        return "aprovado"


def _problema(p: ProblemaPortugues) -> str:
    sugestao = f" Sugestão: {', '.join(p.sugestoes)}." if p.sugestoes else ""
    return f'({p.onde}): {p.mensagem} Trecho: "{p.trecho}"{sugestao}'


def dados_conferidos(dados: DadosDaCandidatura) -> str:
    """O que a conferência usa da vaga (empresa, cargo, palavra-chave): se mudar (ex.: `preparar` de
    novo com o nome da empresa corrigido), a conferência fica desatualizada."""
    return "\x00".join((dados.vaga.empresa, dados.cargo_curto, dados.palavra_principal))


def assinatura(curriculo: str, mensagem: str, vaga: str = "") -> str:
    """Impressão digital dos textos e dos dados da vaga: o `jf.py docx` e o guia avisam se mudaram
    depois da conferência."""
    return hashlib.sha256(f"{curriculo}\x00{mensagem}\x00{vaga}".encode()).hexdigest()[:16]


def _contem(texto: str, frase: str) -> bool:
    return tem_frase(normalizar(frase), normalizar(texto))


# Palavras de nível e de ligação: "Excel básico" está citado se o currículo diz "Excel intermediário".
def _cita_palavra_chave(texto: str, frase: str) -> bool:
    """A frase inteira aparece, ou todas as palavras dela sem contar nível e ligação."""
    if _contem(texto, frase):
        return True
    nucleo = separar_nivel(frase)[0].split()
    return bool(nucleo) and all(_contem(texto, p) for p in nucleo)


def _conhecida(palavra: str, vocabularios: Sequence[Vocabulario]) -> bool:
    return any(v.tem_palavra(palavra) for v in vocabularios)


def _copiado_da_vaga(p: ProblemaPortugues, nomes: set[str]) -> bool:
    """As palavras que o corretor quer trocar estão escritas assim no nome da empresa ou no título da vaga
    (ex.: "LH AGENCIA DE VIAGENS", "Estagio de configuração"): é o nome como a vaga publicou, não erro."""
    trocadas = [w for w in _PALAVRA.findall(p.trecho) if not any(w in s.split() for s in p.sugestoes)]
    return bool(trocadas) and all(w in nomes for w in trocadas)


def filtrar_portugues(
    problemas: Iterable[ProblemaPortugues],
    vocabularios: Sequence[Vocabulario],
    origem: str = "",
    nomes_da_vaga: str = "",
) -> list[ProblemaPortugues]:
    """Tira os falsos problemas: regras que não servem para currículo, "erros de ortografia" em
    nomes que vêm das origens (ex.: nome de empresa, sigla de ferramenta) e trechos escritos assim
    pela própria pessoa (``origem``: currículo base e respostas), como "das sprints" e "sistema web"."""
    saida: list[ProblemaPortugues] = []
    origem_normalizada = normalizar(origem)
    nomes = set(_PALAVRA.findall(nomes_da_vaga))
    for p in problemas:
        if p.regra in REGRAS_IGNORADAS or p.regra.startswith(PREFIXOS_IGNORADOS):
            continue
        if nomes and _copiado_da_vaga(p, nomes):
            continue
        if origem_normalizada and p.trecho.strip() and tem_frase(normalizar(p.trecho), origem_normalizada):
            continue
        palavras = re.findall(r"[^\W\d_]+", p.trecho)
        if (
            p.categoria == CATEGORIA_ORTOGRAFIA
            and palavras
            and all(_conhecida(w, vocabularios) for w in palavras)
        ):
            continue
        saida.append(p)
    return saida


_PALAVRA = re.compile(r"[^\W\d_]+")


def correcoes_seguras(problemas: Iterable[ProblemaPortugues]) -> dict[str, str]:
    """Erros de ortografia que o script corrige sozinho, sem chamar o redator de novo: uma palavra só,
    uma sugestão só, e a sugestão muda apenas acento ou maiúscula ("experiencia" -> "experiência").
    Use depois de filtrar_portugues, para não mexer em nomes que vêm das origens."""
    saida: dict[str, str] = {}
    for p in problemas:
        if p.categoria != CATEGORIA_ORTOGRAFIA or len(p.sugestoes) != 1:
            continue
        certo = p.sugestoes[0]
        if not _PALAVRA.fullmatch(p.trecho) or not _PALAVRA.fullmatch(certo) or certo == p.trecho:
            continue
        if sem_acento(certo) == sem_acento(p.trecho):
            saida[p.trecho] = certo
    return saida


def aplicar_correcoes(texto: str, correcoes: dict[str, str]) -> str:
    """Troca cada palavra errada inteira pela certa (o resto do Markdown fica igual)."""
    for errado, certo in correcoes.items():
        texto = re.sub(rf"(?<!\w){re.escape(errado)}(?!\w)", certo, texto)
    return texto


_ITEM_DE_LISTA = re.compile(r"^(\s*- )(.+)$")
_PALAVRAS_POR_ITEM = 5  # item maior que isso é frase, não item de lista ("Excel, Word, SAP")


def _mesmo_item(item: str, dado: str) -> bool:
    """O item é o dado negado? Com nível, vale a regra de 2026-12-15: quem disse não ter um nível também
    não tem os acima dele ("não tem Excel avançado" tira "Excel avançado", não "Excel intermediário")."""
    item = item.replace("*", "")
    if normalizar(item) == normalizar(dado):
        return True
    assunto, negado = separar_nivel(dado)
    assunto_item, nivel_item = separar_nivel(item)
    return bool(assunto) and assunto_item == assunto and (nivel_item or 1) >= (negado or 1)


def tirar_dado_negado(curriculo: str, dado: str) -> tuple[str, int]:
    """Tira do currículo um dado que a pessoa disse não ter, só onde é seguro: itens curtos de lista
    ("- SAP", "- Excel, Word, SAP"). Frases e parágrafos ficam para o redator. Devolve (texto, quantos)."""
    linhas: list[str] = []
    tirados = 0
    for linha in curriculo.split("\n"):
        achado = _ITEM_DE_LISTA.match(linha)
        if not achado:
            linhas.append(linha)
            continue
        itens = [i.strip() for i in re.split(r"[,;]", achado.group(2))]
        if any(len(i.split()) > _PALAVRAS_POR_ITEM for i in itens):
            linhas.append(linha)
            continue
        ficam = [i for i in itens if not _mesmo_item(i, dado)]
        tirados += len(itens) - len(ficam)
        if ficam:
            linhas.append(achado.group(1) + ", ".join(ficam) if len(ficam) < len(itens) else linha)
    return "\n".join(linhas), tirados


def conferir_textos(
    dados: DadosDaCandidatura,
    curriculo: str,
    mensagem: str,
    origens: Origens,
    *,
    portugues: Sequence[ProblemaPortugues] | None,
    portugues_erro: str = "",
    curriculo_base: str = "",
    respostas: str = "",
) -> Conferencia:
    """Todas as checagens fixas. ``portugues`` = o que o corretor achou (None se não rodou)."""
    v = dados.vaga
    origens = replace(
        origens,
        negados=tuple(dict.fromkeys([*origens.negados, *dados.nao_tem])),
        # soft skills pedidas pela vaga valem como origem (decisão do usuário, 2026-12-16)
        base=origens.base.juntar(Vocabulario.de_texto(" ".join(dados.comportamentos))),
    )
    da_vaga = Vocabulario.de_texto(f"{v.empresa} {v.titulo} {v.cidade} {v.estado}")
    vaga_completa = Vocabulario.de_texto(f"{v.empresa} {v.titulo} {v.cidade} {v.estado}\n{v.descricao}")
    achados = conferir_origem(
        curriculo,
        "currículo",
        origens,
        extras=da_vaga,
        secoes_com_extras=SECOES_COM_DADOS_DA_VAGA,
        incertos=dados.incertos,
    ).achados
    achados += conferir_origem(
        mensagem, "mensagem", origens, extras=vaga_completa, incertos=dados.incertos
    ).achados
    blocos = ler_markdown(curriculo)
    vocabularios = [origens.base, vaga_completa, *(b.vocabulario for b in origens.respostas)]
    relevantes = filtrar_portugues(
        portugues or [], vocabularios, f"{curriculo_base}\n{respostas}", f"{v.empresa}\n{v.titulo}"
    )
    return Conferencia(
        dados=dados,
        achados=achados,
        tem_nome=bool(blocos) and blocos[0].tipo == "nome",
        # currículo geral: não há empresa nem cargo para citar (True = nada a cobrar)
        empresa_na_mensagem=True
        if e_geral(dados)
        else (_contem(mensagem, v.empresa) if empresa_tem_nome(v.empresa) else None),
        cargo_na_mensagem=e_geral(dados) or _contem(mensagem, dados.cargo_curto),
        tem_principal=_cita_palavra_chave(curriculo, dados.palavra_principal),
        faltam_outras=tuple(p for p in dados.outras_palavras if not _cita_palavra_chave(curriculo, p)),
        palavras_da_mensagem=len(mensagem.split()),
        portugues=[p for p in relevantes if p.categoria in CATEGORIAS_DE_ERRO],
        sugestoes=[p for p in relevantes if p.categoria not in CATEGORIAS_DE_ERRO],
        portugues_erro=portugues_erro,
        assinatura=assinatura(curriculo, mensagem, dados_conferidos(dados)),
        titulos_trocados=tuple(titulos_trocados(curriculo, curriculo_base)),
    )


# ---- conferencia.md ------------------------------------------------------------------------------------

TITULO_CONFIRMAR = "Confirmar com a pessoa"  # seção do conferencia.md lida pelo `jf.py perguntas`

_SITUACAO_TEXTO: dict[SituacaoConferencia, str] = {
    "aprovado": "APROVADO: pode gerar o DOCX (python jf.py docx)",
    "confirmar": "CONFIRMAR: há dados sem origem; a pessoa responde com python jf.py perguntas",
    "reprovado": "REPROVADO: o redator precisa corrigir o texto (veja abaixo)",
    "incompleto": "INCOMPLETO: o resto passou, mas a correção de português não rodou",
}
_MARCA_SITUACAO = re.compile(r"^- situação: \*\*(\w+)\*\*", re.MULTILINE)
_MARCA_ASSINATURA = re.compile(r"<!-- assinatura: ([0-9a-f]+) -->")
_MARCA_REPROVADAS = re.compile(r"<!-- reprovadas: (\d+) -->")


def texto_da_conferencia(c: Conferencia, data: str) -> str:
    d = c.dados
    empresa = d.vaga.empresa or "empresa não informada"
    linhas = [
        f"# Conferência: {d.vaga.titulo} ({empresa})",
        "",
        "Gerado por `python jf.py conferir`. Regras fixas, sem IA (seção 8.2 do plano).",
        "",
        f"- situação: **{c.situacao}** ({_SITUACAO_TEXTO[c.situacao]})",
        f"- data: {data}",
        f"- vaga: {d.codigo}",
        "",
    ]
    if c.reprovacoes:
        linhas += ["## O que precisa mudar (reprova o texto)", "", *(f"- {m}" for m in c.reprovacoes), ""]
    confirmar = c.do_tipo("confirmar")
    if confirmar:
        linhas += [
            f"## {TITULO_CONFIRMAR} (dado sem origem no currículo base nem nas respostas)",
            "",
            "Não é mentira: a pessoa pode ter esquecido de contar. A pessoa responde no terminal com "
            "`python jf.py perguntas` (se preferir o chat: "
            f'`python jf.py confirmar "<dado>" sim|nao "<detalhes>" --vaga {d.codigo}`).',
            "Confirmado, o dado fica; não confirmado, sai do texto.",
            "",
            *(f'- "{a.item}" ({a.onde}). Linha: {a.linha}' for a in confirmar),
            "",
        ]
    avisos = [
        f'"{a.item}" ({a.onde}) veio das respostas ({a.rodada}), ainda fora do currículo base.'
        for a in c.do_tipo("so_respostas")
    ]
    if c.faltam_outras:
        avisos.append("palavras-chave da vaga que a pessoa tem e não aparecem: " + ", ".join(c.faltam_outras))
    if c.empresa_na_mensagem is None:
        avisos.append("a vaga não diz o nome da empresa: confira quem contrata antes de enviar")
    if c.palavras_da_mensagem > PALAVRAS_DA_MENSAGEM:
        avisos.append(
            f"a mensagem tem {c.palavras_da_mensagem} palavras: o ideal é até {PALAVRAS_DA_MENSAGEM}"
        )
    avisos += [f"sugestão de estilo {_problema(p)}" for p in c.sugestoes]
    if c.corrigidos:
        avisos.append("o script corrigiu acentos no texto: " + ", ".join(c.corrigidos))
    if c.portugues_erro:
        avisos.append(f"a correção de português não rodou: {c.portugues_erro}")
    if avisos:
        linhas += ["## Avisos (não reprovam)", "", *(f"- {a}" for a in avisos), ""]
    linhas += [
        "## Resumo das checagens",
        "",
        f"- trava contra invenção: {len(confirmar)} para confirmar, {len(c.do_tipo('negado'))} negados",
        f"- empresa na mensagem: {_sim_nao(c.empresa_na_mensagem)}; cargo na mensagem: "
        f"{_sim_nao(c.cargo_na_mensagem)}",
        f"- palavra-chave principal: {d.palavra_principal or '(a vaga não tem)'}"
        + (f" ({_sim_nao(c.tem_principal)})" if d.palavra_principal else ""),
        "- português (LanguageTool local): "
        + ("não rodou" if c.portugues_erro else f"{len(c.portugues)} problema(s)"),
        "",
        f"<!-- assinatura: {c.assinatura} -->",
        f"<!-- reprovadas: {c.reprovadas} -->",
        "",
    ]
    return "\n".join(linhas)


def _sim_nao(valor: bool | None) -> str:
    return "não se aplica" if valor is None else ("sim" if valor else "NÃO")


def ler_reprovadas(texto: str) -> int:
    marca = _MARCA_REPROVADAS.search(texto)
    return int(marca.group(1)) if marca else 0


def contar_reprovadas(anterior: str | None, nova: Conferencia) -> int:
    """Quantas versões diferentes do texto já foram reprovadas, contando a nova. Conferir de novo o
    mesmo texto (ex.: depois de a pessoa responder) não conta como outra rodada."""
    if anterior is None:
        return int(nova.situacao == "reprovado")
    situacao, marca = ler_conferencia(anterior)
    antes = ler_reprovadas(anterior)
    if nova.situacao != "reprovado":
        return antes
    if situacao == "reprovado" and marca == nova.assinatura:
        return max(antes, 1)
    return antes + 1


def ler_conferencia(texto: str) -> tuple[str, str]:
    """(situação, assinatura) gravadas no conferencia.md; ("", "") se não achar."""
    situacao = _MARCA_SITUACAO.search(texto)
    marca = _MARCA_ASSINATURA.search(texto)
    return (situacao.group(1) if situacao else "", marca.group(1) if marca else "")
