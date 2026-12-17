"""Formulário fixo do setup: perguntas de resposta curta que o script gera e lê, sem IA.

O formulário é um arquivo Markdown simples que a pessoa preenche num editor de texto:
- opções: marcar com X dentro dos colchetes, ex.: "- [X] CLT (carteira assinada)";
- respostas curtas: escrever depois dos dois-pontos, ex.: "Cidade (*): Recife";
- linhas que começam com ">" são explicações e são ignoradas na leitura.

A pergunta 8 (experiências fora do currículo) é texto livre: vai para entrada/respostas.md, e
quem a interpreta é o perfilador (IA).
"""

import copy
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any, Literal

from jobfinder.dominio.erros import EntradaInvalida
from jobfinder.dominio.perfil import (
    ESCOLARIDADE,
    ESCOLARIDADE_TEXTO,
    MODALIDADES,
    NIVEIS,
    NIVEIS_IDIOMA,
    REGIMES,
    TEXTO,
)
from jobfinder.dominio.texto import ESTADOS, normalizar, uf

Tipo = Literal["texto", "lista", "numero", "multipla", "unica", "idiomas", "livre"]
ESCOLHAS: frozenset[str] = frozenset({"multipla", "unica"})


@dataclass(frozen=True, slots=True)
class Opcao:
    valor: str | bool
    rotulo: str


@dataclass(frozen=True, slots=True)
class Campo:
    chave: str  # caminho no perfil.yml, ex.: "preferencias.regimes_aceitos"
    rotulo: str  # sem dois-pontos: o ":" separa o rótulo da resposta
    tipo: Tipo
    opcoes: tuple[Opcao, ...] = ()
    obrigatorio: bool = False


@dataclass(frozen=True, slots=True)
class Pergunta:
    numero: int
    titulo: str
    campos: tuple[Campo, ...]
    ajuda: str = ""


SIM_NAO = (Opcao(valor=True, rotulo="Sim"), Opcao(valor=False, rotulo="Não"))
EXPLICACAO: dict[str, str] = {
    "CLT": "CLT (carteira assinada)",
    "PJ": "PJ (você emite nota fiscal como empresa)",
    "estagio": "Estágio (para quem está estudando)",
    "temporario": "Temporário (contrato com prazo para acabar)",
    "aprendiz": "Jovem aprendiz (de 14 a 24 anos, trabalho junto com um curso)",
    "autonomo": "Autônomo (trabalha por conta própria, sem carteira)",
    "remoto": "Remoto (trabalhar de casa)",
    "hibrido": "Híbrido (parte em casa, parte na empresa)",
    "presencial": "Presencial (todos os dias na empresa)",
    "sem_experiencia": "Primeiro emprego (sem experiência)",
    "junior": "Júnior (pouca experiência)",
    "pleno": "Pleno (experiência média)",
    "senior": "Sênior (muita experiência)",
}


def _opcoes(valores: Iterable[str], textos: Mapping[str, str]) -> tuple[Opcao, ...]:
    return tuple(Opcao(v, textos.get(v) or TEXTO.get(v, v).capitalize()) for v in valores)


NIVEIS_TEXTO = {**EXPLICACAO, "aprendiz": "Jovem aprendiz", "estagio": "Estágio"}

PERGUNTAS: tuple[Pergunta, ...] = (
    Pergunta(1, "Cargos", (
        Campo("cargos_desejados", "Cargos ou funções que você procura (*)", "lista", obrigatorio=True),
        Campo("cargos_descartados", "Cargos que você NÃO quer de jeito nenhum", "lista"),
    ), "Separe com vírgula. Exemplo: atendente, recepcionista, auxiliar administrativo"),
    Pergunta(2, "Tipos de contrato", (
        Campo("preferencias.regimes_aceitos", "Tipos de contrato que você aceita (*)", "multipla",
              _opcoes(REGIMES, EXPLICACAO), obrigatorio=True),
    ), "Pode marcar mais de um."),
    Pergunta(3, "Onde trabalhar", (
        Campo("preferencias.modalidades_aceitas", "Formas de trabalho que você aceita (*)", "multipla",
              _opcoes(MODALIDADES, EXPLICACAO), obrigatorio=True),
        Campo("preferencias.cidades_aceitas",
              "Cidades onde aceita trabalhar (só para híbrido ou presencial)", "lista"),
    ), "Pode marcar mais de um. Cidade de outro estado: escreva com a sigla (ex.: Juazeiro-BA)."),
    Pergunta(4, "Nível da vaga", (
        Campo("preferencias.niveis", "Níveis de vaga que fazem sentido para você (*)", "multipla",
              _opcoes(NIVEIS, NIVEIS_TEXTO), obrigatorio=True),
    ), "Pode marcar mais de um."),
    Pergunta(5, "Onde você mora e horários", (
        Campo("localizacao.cidade", "Cidade onde você mora (*)", "texto", obrigatorio=True),
        Campo("localizacao.estado", "Estado (sigla, por exemplo SP) (*)", "texto", obrigatorio=True),
        Campo("disponibilidade.horarios", "Horários que você aceita", "texto"),
        Campo("disponibilidade.aceita_turno", "Aceita trabalhar em turnos (noite, revezamento)?",
              "unica", SIM_NAO),
        Campo("disponibilidade.aceita_fim_de_semana", "Aceita trabalhar no fim de semana?",
              "unica", SIM_NAO),
    ), "Horários: por exemplo, comercial, manhã, tarde, noite."),
    Pergunta(6, "Salário e benefícios", (
        Campo("salario_minimo", "Menor salário que você aceita, em reais por mês", "numero"),
        Campo("beneficios_essenciais", "Benefícios que você não abre mão", "lista"),
    ), "Salário: só o número, por exemplo 1800. Benefícios: por exemplo vale-transporte, plano de saúde"),
    Pergunta(7, "Escolaridade e idiomas", (
        Campo("escolaridade.nivel", "Sua escolaridade (*)", "unica",
              _opcoes(ESCOLARIDADE, {k: v.capitalize() for k, v in ESCOLARIDADE_TEXTO.items()}),
              obrigatorio=True),
        Campo("escolaridade.curso", "Curso (se tiver)", "texto"),
        Campo("escolaridade.instituicao", "Escola ou faculdade", "texto"),
        Campo("escolaridade.conclusao", "Ano em que terminou (ou previsão, se ainda estuda)", "texto"),
        Campo("idiomas", "Idiomas além do português, com o nível", "idiomas"),
    ), "Idiomas: por exemplo, Inglês - básico, Espanhol - intermediário. "
       "Níveis: básico, intermediário, avançado ou fluente. Se não fala outro idioma, deixe em branco."),
    Pergunta(8, "Experiências que não estão no currículo", (
        Campo("respostas", "Resposta", "livre"),
    ), "Escreva aqui, do seu jeito, experiências, cursos, ferramentas ou certificados que você tem e "
       "que não estão no currículo. Diga onde e quando. Pode usar várias linhas."),
    Pergunta(9, "Equipamento (só se aceitar trabalho remoto)", (
        Campo("equipamento.computador", "Computador próprio para trabalhar", "texto"),
        Campo("equipamento.internet", "Internet em casa", "texto"),
    ), "Por exemplo: notebook próprio; internet fibra 100 mega."),
    Pergunta(10, "Palavras que eliminam a vaga", (
        Campo("palavras_eliminatorias", "Palavras que fariam você recusar a vaga", "lista"),
    ), "Separe com vírgula. Exemplo: comissão, meta agressiva, porta a porta"),
    Pergunta(11, "Contato", (
        Campo("contato.email", "E-mail", "texto"),
        Campo("contato.telefone", "Telefone", "texto"),
        Campo("contato.linkedin", "Link do LinkedIn (se tiver)", "texto"),
    )),
    Pergunta(12, "Vagas para PcD", (
        Campo("pcd", "Você é pessoa com deficiência (PcD)?", "unica", SIM_NAO),
        Campo("vagas_afirmativas",
              "Quer ver só vagas afirmativas (abertas a pessoas com deficiência)?", "unica", SIM_NAO),
    ), "Só serve para separar as vagas exclusivas para PcD e, se você quiser, buscar só vagas abertas "
       "a PcD. Se não quiser dizer, deixe em branco."),
)  # fmt: skip

FUSOS: dict[str, str] = {
    "AC": "America/Rio_Branco", "AL": "America/Maceio", "AP": "America/Belem", "AM": "America/Manaus",
    "BA": "America/Bahia", "CE": "America/Fortaleza", "MA": "America/Fortaleza", "MT": "America/Cuiaba",
    "MS": "America/Campo_Grande", "PA": "America/Belem", "PB": "America/Fortaleza", "PE": "America/Recife",
    "PI": "America/Fortaleza", "RN": "America/Fortaleza", "RO": "America/Porto_Velho",
    "RR": "America/Boa_Vista", "SE": "America/Maceio", "TO": "America/Araguaina",
}  # fmt: skip
FUSO_PADRAO = "America/Sao_Paulo"
SIGLAS: frozenset[str] = frozenset(ESTADOS.values())
CAMPOS_DE_HABILIDADES: tuple[str, ...] = ("palavras_chave", "requisitos_que_nao_tem", "pendencias")
_NENHUM = frozenset({"nenhum", "nenhuma", "nao", "nao tenho", "nao falo"})
_CHECKBOX = re.compile(r"^-?\s*\[\s*([xX✓✔*])?\s*\]\s*(.*)$")
_PERGUNTA = re.compile(r"^##\s*(\d+)\s*[.)-]")


@dataclass(slots=True)
class RespostasFormulario:
    valores: dict[str, Any] = field(default_factory=dict)  # chave do perfil -> valor
    livre: str = ""  # pergunta 8, com as palavras da pessoa


# ---- utilitários -------------------------------------------------------------------------------------


def _curto(rotulo: str) -> str:
    return normalizar(rotulo.split(" (", 1)[0])


def _pegar(dados: Mapping[str, Any], chave: str) -> Any:  # noqa: ANN401 - valor do YAML
    atual: Any = dados
    for parte in chave.split("."):
        if not isinstance(atual, Mapping):
            return None
        atual = atual.get(parte)
    return atual


def _colocar(dados: dict[str, Any], chave: str, valor: object) -> None:
    *caminho, ultima = chave.split(".")
    atual = dados
    for parte in caminho:
        if not isinstance(atual.get(parte), dict):
            atual[parte] = {}
        atual = atual[parte]
    atual[ultima] = valor


def _vazio(tipo: Tipo) -> object:
    return [] if tipo in {"lista", "multipla", "idiomas"} else (None if tipo in {"numero", "unica"} else "")


def campos() -> list[Campo]:
    return [c for p in PERGUNTAS for c in p.campos]


# ---- gerar ------------------------------------------------------------------------------------------


def _texto_do_valor(campo: Campo, valor: object) -> str:
    if valor is None or valor in ("", []):
        return ""
    if campo.tipo == "idiomas" and isinstance(valor, list):
        return ", ".join(
            f"{i.get('idioma')} - {TEXTO.get(str(i.get('nivel')), i.get('nivel'))}"
            for i in valor
            if isinstance(i, Mapping)
        )
    if isinstance(valor, list):
        return ", ".join(str(v) for v in valor)
    if isinstance(valor, float) and valor.is_integer():
        return str(int(valor))
    return " ".join(str(valor).split())  # resposta curta: sempre numa linha só


def renderizar(nome: str, valores: Mapping[str, Any]) -> str:
    """O formulário em Markdown, já preenchido com ``valores`` (chave do perfil -> valor)."""
    linhas = [
        f"# Formulário do JobFinder: {nome}",
        "",
        "> Como preencher:",
        "> - Marque as opções com um X dentro dos colchetes, assim: [X]",
        "> - Escreva as respostas curtas depois dos dois-pontos, na mesma linha.",
        "> - Não apague os títulos (linhas com ##) nem os textos antes dos dois-pontos.",
        "> - As perguntas com (*) são obrigatórias. As outras podem ficar em branco.",
        "> - O que já veio preenchido foi tirado do seu currículo ou do perfil: confira e corrija.",
        "> - Ao terminar, salve o arquivo e avise.",
        "> - Quem lê as respostas é o comando: python jf.py preferencias",
    ]
    for pergunta in PERGUNTAS:
        linhas += ["", f"## {pergunta.numero}. {pergunta.titulo}", ""]
        if pergunta.ajuda:
            linhas += [f"> {pergunta.ajuda}", ""]
        for campo in pergunta.campos:
            valor = valores.get(campo.chave)
            if campo.tipo in ESCOLHAS:
                marcados = valor if isinstance(valor, list) else [valor]
                linhas.append(f"### {campo.rotulo}")
                linhas += [
                    f"- [{'X' if o.valor in marcados and valor is not None else ' '}] {o.rotulo}"
                    for o in campo.opcoes
                ]
                linhas.append("")
            elif campo.tipo == "livre":
                linhas += [str(valor or ""), ""]
            else:
                linhas.append(f"{campo.rotulo}: {_texto_do_valor(campo, valor)}".rstrip())
    return "\n".join(linhas).rstrip() + "\n"


def valores_do_perfil(perfil: Mapping[str, Any]) -> dict[str, Any]:
    """O que o perfil já tem, para vir preenchido no formulário."""
    valores = {}
    for campo in campos():
        valor = _pegar(perfil, campo.chave)
        if valor is not None and valor not in ("", []):
            valores[campo.chave] = valor
    return valores


_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_TELEFONE = re.compile(r"\(?\b\d{2}\)?\s?9?\s?\d{4}[-\s]?\d{4}\b")
_LINKEDIN = re.compile(r"(?:https?://)?(?:www\.)?linkedin\.com/in/[\w%-]+/?", re.IGNORECASE)
_CIDADE_UF = re.compile(
    r"([A-ZÀ-Ú][\wÀ-ú]+(?:[ \t]+(?:d[aeo]s?[ \t]+)?[A-ZÀ-Ú][\wÀ-ú]+)*)[ \t]*[-–—/][ \t]*([A-Z]{2})\b"
)


# Títulos de seção comuns em currículos (sem acento, minúsculas): marcam onde uma seção começa e termina.
_SECOES_DO_CURRICULO = frozenset(
    {
        "formacao", "formacao academica", "escolaridade", "educacao", "idiomas", "linguas",
        "experiencia", "experiencias", "experiencia profissional", "historico profissional",
        "cursos", "cursos complementares", "projetos", "ferramentas", "habilidades", "competencias",
        "objetivo", "resumo", "resumo profissional", "perfil", "perfil profissional", "certificacoes",
        "certificados", "informacoes adicionais", "contato", "qualificacoes", "conhecimentos",
    }
)  # fmt: skip
_ESCOLARIDADE_TITULOS = ("formacao", "formacao academica", "escolaridade", "educacao")
_IDIOMAS_TITULOS = ("idiomas", "linguas")
_CURSANDO = re.compile(r"\b(cursando|em andamento|em curso|previsao|previst\w*|trancad\w*|incomplet\w*)\b")
# Partes de uma linha de formação: vírgula, barra vertical, ponto e vírgula, hífen ou travessão entre
# espaços, e o ponto antes de "Conclusão prevista..." (sem quebrar abreviações como "Univ. Federal").
_PARTES_FORMACAO = re.compile(
    r"\s*[,|;]\s*|\s+[-–—]\s+|\.\s+(?=(?:conclus|previs|cursando|in[ií]cio|t[eé]rmino))", re.IGNORECASE
)
_GRAU_NO_CURSO = re.compile(
    r"^(?:bacharelado|licenciatura|gradua[cç][aã]o|tecn[oó]logo)\s+em\s+", re.IGNORECASE
)
_CONCLUIDO = re.compile(r"\b(conclu\w*|complet\w*|formad[oa])\b")
_POS = re.compile(r"\b(pos[- ]graduacao|mba|especializacao|mestrado|doutorado)\b")
_SUPERIOR = re.compile(
    r"\b(graduacao|bacharelado|licenciatura|engenharia|tecnologo|tecnologia em|faculdade|universidade)\b"
)
_TECNICO = re.compile(r"\b(tecnico em|curso tecnico)\b")
_MEDIO = re.compile(r"\bensino medio\b")
_ESCOLA = re.compile(r"\b(universidade|faculdade|instituto|escola|centro|colegio|senai|senac|ifpe|uf\w*)\b")
_ANO = re.compile(r"\b(19|20)\d{2}\b")


def _secao(texto: str, titulos: Iterable[str]) -> list[str]:
    """Linhas (sem marcador de lista) da primeira seção com um destes títulos ("## Formação" ou só
    "Formação" numa linha), até a próxima seção."""
    alvos = set(titulos)
    linhas: list[str] = []
    dentro = False
    for bruta in texto.splitlines():
        titulo = normalizar(bruta.strip().strip("#*: ").strip())
        if titulo in _SECOES_DO_CURRICULO or bruta.lstrip().startswith("#"):
            if dentro:
                break
            dentro = titulo in alvos
            continue
        if dentro and (limpa := bruta.strip().lstrip("-*• ").strip()):
            linhas.append(limpa)
    return linhas


def _nivel_da_formacao(linha: str) -> str:
    """Nível de escolaridade de uma linha de formação, só quando está claro (senão, "")."""
    n = normalizar(linha)
    if _CURSANDO.search(n):
        return "superior_cursando" if _SUPERIOR.search(n) and not _POS.search(n) else ""
    if not _CONCLUIDO.search(n):
        return ""
    for regex, nivel in ((_POS, "pos"), (_SUPERIOR, "superior"), (_TECNICO, "tecnico"), (_MEDIO, "medio")):
        if regex.search(n):
            return nivel
    return ""


def _escolaridade(texto: str) -> dict[str, Any]:
    """Escolaridade da primeira linha da seção de formação, quando o nível está claro no texto
    (ex.: "Engenharia da Computação, Universidade X, concluído em 2025")."""
    linhas = _secao(texto, _ESCOLARIDADE_TITULOS)
    nivel = _nivel_da_formacao(linhas[0]) if linhas else ""
    if not nivel:
        return {}
    valores: dict[str, Any] = {"escolaridade.nivel": nivel}
    partes = [p.strip(" .") for p in _PARTES_FORMACAO.split(linhas[0]) if p.strip(" .")]
    if nivel != "medio" and partes and not _ESCOLA.search(normalizar(partes[0])):
        valores["escolaridade.curso"] = _GRAU_NO_CURSO.sub("", partes[0])
    if escola := next((p for p in partes if _ESCOLA.search(normalizar(p))), ""):
        valores["escolaridade.instituicao"] = escola
    if anos := [a.group(0) for a in _ANO.finditer(linhas[0])]:
        valores["escolaridade.conclusao"] = anos[-1]
    return valores


def _idiomas(texto: str) -> list[dict[str, str]]:
    """Idiomas com nível claro da seção de idiomas (sem o português)."""
    idiomas: list[dict[str, str]] = []
    for linha in _secao(texto, _IDIOMAS_TITULOS):
        if normalizar(linha).startswith("portugues"):
            continue
        try:
            idiomas += _ler_idiomas(linha.rstrip("."))
        except ValueError:
            continue
    return idiomas


def dados_do_curriculo(texto: str) -> dict[str, Any]:
    """Dados óbvios do currículo (e-mail, telefone, LinkedIn, cidade e UF; escolaridade e idiomas
    quando estão claros), para pré-preencher. A pessoa confere tudo no formulário."""
    valores: dict[str, Any] = {}
    for chave, regex in (("contato.email", _EMAIL), ("contato.linkedin", _LINKEDIN)):
        if achado := regex.search(texto):
            valores[chave] = achado.group(0)
    if achado := _TELEFONE.search(texto):
        valores["contato.telefone"] = achado.group(0).strip()
    for achado in _CIDADE_UF.finditer(texto):
        if achado.group(2) in SIGLAS:
            valores["localizacao.cidade"], valores["localizacao.estado"] = achado.group(1), achado.group(2)
            break
    valores.update(_escolaridade(texto))
    if idiomas := _idiomas(texto):
        valores["idiomas"] = idiomas
    return valores


# ---- ler --------------------------------------------------------------------------------------------


def _ler_numero(texto: str) -> int:
    limpo = re.sub(r"[^\d,.]", "", texto)
    limpo = limpo.split(",", 1)[0].replace(".", "")
    if not limpo:
        raise ValueError(texto)
    return int(limpo)


def _ler_lista(texto: str) -> list[str]:
    itens = [i.strip() for i in re.split(r"[,;]", texto) if i.strip()]
    return [] if len(itens) == 1 and normalizar(itens[0]) in _NENHUM else itens


def _ler_idiomas(texto: str) -> list[dict[str, str]]:
    idiomas = []
    for item in _ler_lista(texto):
        palavras = normalizar(item).replace("-", " ").replace("(", " ").replace(")", " ").split()
        niveis = [p for p in palavras if p in NIVEIS_IDIOMA]
        if len(niveis) != 1:
            raise ValueError(item)
        nome = re.split(r"\s*[-–:(]\s*|\s+(?=\S+$)", item.strip(), maxsplit=1)[0].strip()
        # "Inglês avançado – Escola X": o nível vem colado ao nome
        nome = " ".join(p for p in nome.split() if normalizar(p) not in NIVEIS_IDIOMA)
        if not nome:
            raise ValueError(item)
        idiomas.append({"idioma": nome[0].upper() + nome[1:], "nivel": niveis[0]})
    return idiomas


def _ler_curto(campo: Campo, texto: str) -> object:
    if campo.tipo == "numero":
        return _ler_numero(texto)
    if campo.tipo == "lista":
        return _ler_lista(texto)
    if campo.tipo == "idiomas":
        return _ler_idiomas(texto)
    return texto


def _achar_opcao(campo: Campo, texto: str) -> Opcao | None:
    alvo = normalizar(texto)
    for opcao in campo.opcoes:
        if alvo in (normalizar(opcao.rotulo), _curto(opcao.rotulo)):
            return opcao
    return None


class _Leitor:
    """Lê o formulário linha a linha e junta todos os problemas, para mostrar de uma vez."""

    def __init__(self) -> None:
        self.respostas = RespostasFormulario()
        self.problemas: list[str] = []
        self.pergunta: Pergunta | None = None
        self.escolha: Campo | None = None
        self.marcados: dict[str, list[str | bool]] = {}
        self.livre: list[str] = []

    def linha(self, bruta: str) -> None:
        s = bruta.strip()
        if s.startswith(">") or s.startswith("<!--") or s.startswith("# "):
            return
        if not s.startswith("###") and (m := _PERGUNTA.match(s)):
            self._nova_pergunta(int(m.group(1)), s)
            return
        if self.pergunta is None or not s:
            if self.pergunta and self.pergunta.campos[0].tipo == "livre":
                self.livre.append("")
            return
        if self.pergunta.campos[0].tipo == "livre":
            self.livre.append(bruta.rstrip())
        elif s.startswith("###"):
            self._nova_escolha(self.pergunta, s.lstrip("#").strip())
        elif m := _CHECKBOX.match(s):
            self._marcar(bool(m.group(1)), m.group(2))
        elif ":" in s:
            self._resposta_curta(self.pergunta, *s.split(":", 1))
        else:
            self._problema(f"linha não entendida: {s!r}")

    def _problema(self, texto: str) -> None:
        onde = f"Pergunta {self.pergunta.numero}" if self.pergunta else "Início"
        self.problemas.append(f"{onde}: {texto}")

    def _nova_pergunta(self, numero: int, linha: str) -> None:
        self.escolha = None
        self.pergunta = next((p for p in PERGUNTAS if p.numero == numero), None)
        if self.pergunta is None:
            self.problemas.append(f"Pergunta desconhecida: {linha!r}")

    def _nova_escolha(self, pergunta: Pergunta, rotulo: str) -> None:
        alvo = normalizar(rotulo)
        self.escolha = next(
            (c for c in pergunta.campos if c.tipo in ESCOLHAS and normalizar(c.rotulo) == alvo), None
        )
        if self.escolha is None:
            self._problema(f"título de opções não reconhecido: {rotulo!r} (não mude esses títulos)")

    def _marcar(self, marcado: bool, texto: str) -> None:
        if self.escolha is None:
            self._problema(f"opção fora do lugar: {texto!r}")
            return
        opcao = _achar_opcao(self.escolha, texto)
        if opcao is None:
            self._problema(f"opção não reconhecida em '{self.escolha.rotulo}': {texto!r}")
        elif marcado:
            self.marcados.setdefault(self.escolha.chave, []).append(opcao.valor)

    def _resposta_curta(self, pergunta: Pergunta, rotulo: str, texto: str) -> None:
        alvo = normalizar(rotulo)
        campo = next(
            (c for c in pergunta.campos if c.tipo not in ESCOLHAS and normalizar(c.rotulo) == alvo),
            None,
        )
        if campo is None:
            self._problema(
                f"campo não reconhecido: {rotulo.strip()!r} (não mude o texto antes dos dois-pontos)"
            )
            return
        texto = texto.strip()
        if not texto:
            return
        try:
            self.respostas.valores[campo.chave] = _ler_curto(campo, texto)
        except ValueError:
            exemplo = {
                "numero": "só o número, por exemplo 1800",
                "idiomas": "idioma e nível, por exemplo Inglês - básico",
            }.get(campo.tipo, "")
            self._problema(f"resposta não entendida em '{campo.rotulo}': {texto!r} ({exemplo})")

    def terminar(self) -> RespostasFormulario:
        for campo in campos():
            if campo.tipo not in ESCOLHAS or campo.chave not in self.marcados:
                continue
            marcados = self.marcados[campo.chave]
            if campo.tipo == "unica":
                if len(marcados) > 1:
                    self.problemas.append(f"'{campo.rotulo}': marque só uma opção.")
                self.respostas.valores[campo.chave] = marcados[0]
            else:
                self.respostas.valores[campo.chave] = [o.valor for o in campo.opcoes if o.valor in marcados]
        self.respostas.livre = "\n".join(self.livre).strip()
        self._conferir()
        return self.respostas

    def _conferir(self) -> None:
        valores = self.respostas.valores
        for pergunta in PERGUNTAS:
            for campo in pergunta.campos:
                if campo.obrigatorio and not valores.get(campo.chave):
                    self.problemas.append(f"Pergunta {pergunta.numero}: falta responder '{campo.rotulo}'.")
        if estado := valores.get("localizacao.estado"):
            sigla = uf(str(estado))
            if sigla not in SIGLAS:
                self.problemas.append(
                    f"Pergunta 5: estado não reconhecido: {estado!r} (use a sigla, ex.: SP)."
                )
            valores["localizacao.estado"] = sigla


def ler_formulario(texto: str) -> RespostasFormulario:
    """Lê o formulário preenchido. Levanta EntradaInvalida com a lista de todos os problemas."""
    leitor = _Leitor()
    for linha in texto.splitlines():
        leitor.linha(linha)
    respostas = leitor.terminar()
    if leitor.problemas:
        raise EntradaInvalida(
            "O formulário tem problemas. Corrija e rode de novo:\n"
            + "\n".join(f"  - {p}" for p in leitor.problemas)
        )
    return respostas


# ---- aplicar no perfil -------------------------------------------------------------------------------


def aplicar_no_perfil(base: Mapping[str, Any], respostas: RespostasFormulario) -> dict[str, Any]:
    """Novo perfil: a parte fixa vem toda do formulário (o que ficou em branco fica vazio);
    o resto (habilidades, pendências) continua como estava em ``base``."""
    perfil = copy.deepcopy(dict(base))
    for campo in campos():
        if campo.tipo != "livre":
            _colocar(perfil, campo.chave, respostas.valores.get(campo.chave, _vazio(campo.tipo)))
    estado = respostas.valores.get("localizacao.estado", "")
    _colocar(perfil, "localizacao.fuso", FUSOS.get(str(estado), FUSO_PADRAO))
    return perfil


def aplicar_habilidades(perfil: Mapping[str, Any], habilidades: Mapping[str, Any]) -> dict[str, Any]:
    """Junta o que o perfilador gravou em entrada/habilidades.yml. Só aceita as listas de habilidades:
    a parte fixa do perfil é sempre do formulário."""
    estranhas = set(habilidades) - set(CAMPOS_DE_HABILIDADES)
    if estranhas:
        raise EntradaInvalida(
            f"entrada/habilidades.yml só pode ter {', '.join(CAMPOS_DE_HABILIDADES)}; "
            f"tem também: {', '.join(sorted(estranhas))}."
        )
    novo = copy.deepcopy(dict(perfil))
    for chave in CAMPOS_DE_HABILIDADES:
        if chave not in habilidades:
            continue
        valor = habilidades[chave]
        if valor is None:
            valor = []
        if not isinstance(valor, list) or not all(isinstance(v, str) for v in valor):
            raise EntradaInvalida(f"Em entrada/habilidades.yml, '{chave}' precisa ser uma lista de textos.")
        novo[chave] = valor
    return novo


def bloco_de_respostas(data: str, rodada: str, texto: str) -> str:
    """Trecho acrescentado em entrada/respostas.md, com a data e a rodada."""
    return f"\n## {data}, {rodada}\n\n{texto.strip()}\n"
