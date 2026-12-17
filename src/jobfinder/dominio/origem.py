"""Trava contra invenção (seção 8.2 do plano): todo dado do texto gerado precisa ter origem.

Origens aceitas, em pé de igualdade: o curriculo-base.md, as respostas da pessoa (entrada/respostas.md)
e o que ela preencheu no formulário (contato, escolaridade, idiomas, disponibilidade e preferências do
perfil.yml).

O que o script confere (regra fixa, sem IA):
- **números e datas** (ex.: 2024, 03/2024, telefone): têm de aparecer nas origens;
- **e-mails e endereços de site**: têm de aparecer nas origens, iguais;
- **nomes** (palavras com letra maiúscula, siglas): nomes de empresas, escolas, cargos, cursos,
  ferramentas e certificados. Cada palavra precisa existir nas origens; aceita variações da mesma
  palavra ("organizei" e "organização") e ignora palavras comuns de currículo ("Experiência");
- **o que a pessoa disse que não tem** (respostas "não" e ``requisitos_que_nao_tem``): não pode
  aparecer no texto;
- **requisitos incertos da vaga** que aparecem no texto: viram pergunta.

Dado sem origem não é tratado como mentira: vira "confirmar" (pergunta à pessoa). Dado que só está
nas respostas (ainda fora do currículo base) é aceito, com um aviso.
"""

import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from functools import partial
from typing import Any, Literal

from jobfinder.dominio.texto import normalizar, sem_acento, tem_frase

TipoAchado = Literal["confirmar", "negado", "so_respostas"]
TAMANHO_MINIMO_PARA_VARIACAO = 5

_EMAIL_OU_SITE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+|(?:https?://|www\.)\S+|\b[\w-]+\.com(?:\.br)?/\S*")
_NUMERO = re.compile(r"\d+(?:[.,/:-]\d+)*")
_PALAVRA = re.compile(r"[^\W\d_]+(?:-[^\W\d_]+)*")
# "- Excel avançado: não." (resposta negativa gravada por `jf.py responder` ou `jf.py confirmar`)
# O item vai até o primeiro ":" (o detalhe pode ter "não", como em "- X: sim. detalhe: não precisa").
_RESPOSTA_NAO = re.compile(r"^\s*-\s*([^:]+?):\s*n[ãa]o\b", re.IGNORECASE)
# "- Excel avançado: sim." (resposta positiva: desfaz um "não" anterior sobre o mesmo item)
_RESPOSTA_SIM = re.compile(r"^\s*-\s*([^:]+?):\s*sim\b", re.IGNORECASE)
_TITULO_DE_BLOCO = re.compile(r"^##\s+(.+)$")

_SUFIXOS_TEXTO = """
amentos imentos amento imento acoes icoes mente idades idade ancia encia istas ista adoras adores adora ador
antes ante aveis ivel avel icos icas ico ica ivos ivas ivo iva acao icao ados adas idos idas ado ada ido ida
ando endo indo aram eram iram avam ava iam ia ei ou eu iu ar er ir os as es s a o e i
"""
_SUFIXOS = sorted(_SUFIXOS_TEXTO.split(), key=len, reverse=True)

# Palavras de currículo e de mensagem que não são dados (títulos de seção, verbos comuns, saudações,
# meses e palavras de ligação). Comparadas pela raiz, então "Realizei" e "realizar" contam igual.
_COMUNS_TEXTO = """
experiencia experiencias profissional profissionais formacao academica resumo objetivo objetivos curso cursos
idiomas idioma habilidades habilidade ferramentas ferramenta competencias competencia qualificacoes
informacoes adicionais dados pessoais contato perfil atividades atividade principais responsabilidades
conhecimentos conhecimento telefone celular email e-mail cidade endereco linkedin disponivel disponibilidade
periodo atual atualmente hoje presente cursando concluido concluida previsao prevista conclusao nivel basico
intermediario avancado fluente nativo sobre eu meu minha meus minhas sou tenho estou busco procuro gostaria
interesse interessada interessado oportunidade oportunidades vaga vagas candidatura empresa equipe time area
setor prezados prezada prezado prezadas ola bom boa dia tarde noite atenciosamente obrigado obrigada
cordialmente agradeco agradecimento fico disposicao coloco segue anexo curriculo sr sra realizei realizar
executei executar responsavel participei participar desenvolvi desenvolver garantir contribuir colaborar
acompanhar elaborar manter suporte rotina rotinas tarefas tarefa principais destaque destaques
janeiro fevereiro marco abril maio junho julho agosto setembro outubro novembro dezembro
para pelo pela pelos pelas como com sem desde durante tambem alem assim este esta esse essa estes estas
nesse nessa neste nesta isso aqui onde quando muito muita mais menos sempre ainda entre sobre ate apos antes
cada todo toda todos todas outro outra outros outras qual quais porque pois porem contudo entao
uso usei usou usava usa fiz fez faz fui foi era sou assunto tem tinha teve possui
criou criei trabalhou trabalhei atuou atuei ajudou ajudei cuidou cuidei organizou organizei participou
nome linguagem linguagens framework frameworks biblioteca bibliotecas versionamento ambiente metodo metodos
metodologia metodologias codigo tecnologia tecnologias contrato contratos aceito aceita aceitas
inclui incluindo esses essas aquele aquela aqueles aquelas nosso nossa nossos nossas ele ela eles elas me lhe
acredito acreditar trago trazer creio espero esperar coloco-me desejo apresentacao apresento
atuo atuar envio enviar trabalho possuo ofereco oferecer sigo estudo faco realizo organizo atendo domino
emito emitir comportamentais comportamental tecnicas tecnicos digitais sistemas outros outras
"""


def raiz(palavra: str) -> str:
    """Raiz aproximada de uma palavra em português ("organizei", "organização" -> "organiz")."""
    p = sem_acento(palavra)
    if len(p) <= 4:
        return p
    for sufixo in _SUFIXOS:
        if p.endswith(sufixo) and len(p) - len(sufixo) >= 3:
            return p[: -len(sufixo)]
    return p


_RAIZES_COMUNS = frozenset(raiz(p) for p in _COMUNS_TEXTO.split())


def _numeros(texto: str) -> set[str]:
    """Números do texto e as partes deles ("03/2024" -> {"03/2024", "03", "2024"})."""
    saida: set[str] = set()
    for n in _NUMERO.findall(texto):
        saida.add(n)
        saida.update(p for p in re.split(r"[.,/:-]", n) if p)
    return saida


def _sem_enderecos(texto: str) -> str:
    return _EMAIL_OU_SITE.sub(" ", texto)


@dataclass(frozen=True, slots=True)
class Vocabulario:
    raizes: frozenset[str]
    numeros: frozenset[str]
    enderecos: frozenset[str]  # e-mails e sites, em minúsculas
    siglas: frozenset[str]  # palavras inteiras, sem acento (para siglas: comparação exata)

    @classmethod
    def de_texto(cls, texto: str) -> "Vocabulario":
        enderecos = frozenset(e.lower().rstrip(".,;)") for e in _EMAIL_OU_SITE.findall(texto))
        resto = _sem_enderecos(texto)
        palavras = _PALAVRA.findall(resto)
        return cls(
            raizes=frozenset(raiz(p) for p in palavras),
            numeros=frozenset(_numeros(resto)),
            enderecos=enderecos,
            siglas=frozenset(sem_acento(p) for p in palavras),
        )

    def juntar(self, outro: "Vocabulario") -> "Vocabulario":
        return Vocabulario(
            raizes=self.raizes | outro.raizes,
            numeros=self.numeros | outro.numeros,
            enderecos=self.enderecos | outro.enderecos,
            siglas=self.siglas | outro.siglas,
        )

    def tem_palavra(self, palavra: str) -> bool:
        if palavra.isupper() and len(palavra) <= 4:  # sigla curta (SAP, CNH, RH): só igual
            return sem_acento(palavra) in self.siglas
        r = raiz(palavra)
        if r in self.raizes:
            return True
        if len(r) < TAMANHO_MINIMO_PARA_VARIACAO:
            return False
        return any(
            len(outra) >= TAMANHO_MINIMO_PARA_VARIACAO and (outra.startswith(r) or r.startswith(outra))
            for outra in self.raizes
        )


@dataclass(frozen=True, slots=True)
class BlocoDeRespostas:
    rodada: str  # título do bloco em respostas.md (data e rodada)
    vocabulario: Vocabulario


@dataclass(frozen=True, slots=True)
class Origens:
    base: Vocabulario  # curriculo-base.md + formulário (perfil.yml)
    respostas: tuple[BlocoDeRespostas, ...]
    negados: tuple[str, ...]  # o que a pessoa disse não ter (texto original)

    def rodada_de(self, achar: Callable[[Vocabulario], bool]) -> str | None:
        return next((b.rodada for b in self.respostas if achar(b.vocabulario)), None)


# "preferencias" (cidades, contratos, modalidades): o que a pessoa marcou no formulário também é origem,
# para o objetivo do currículo base poder dizer "presencial em Belém ou Ananindeua" (2026-12-17).
CAMPOS_DO_FORMULARIO = (
    "nome", "contato", "localizacao", "escolaridade", "idiomas", "disponibilidade", "preferencias",
)  # fmt: skip


def _valores(dado: object) -> Iterable[str]:
    if isinstance(dado, Mapping):
        for valor in dado.values():
            yield from _valores(valor)
    elif isinstance(dado, list):
        for valor in dado:
            yield from _valores(valor)
    elif dado is not None and not isinstance(dado, bool):
        yield str(dado)


def _blocos_de_respostas(texto: str) -> list[tuple[str, list[str]]]:
    blocos: list[tuple[str, list[str]]] = [("respostas.md", [])]
    for linha in texto.splitlines():
        if achado := _TITULO_DE_BLOCO.match(linha.strip()):
            blocos.append((achado.group(1).strip(), []))
        else:
            blocos[-1][1].append(linha)
    return blocos


_DA_ESCOLARIDADE: dict[str, str] = {
    "medio": "ensino médio completo",
    "tecnico": "curso técnico técnica formado formada",
    "superior_cursando": "graduação graduando graduanda ensino superior cursando",
    "superior": "graduação graduado graduada formado formada bacharel bacharelado ensino superior completo",
}


def palavras_da_escolaridade(escolaridade: object) -> str:
    """Palavras que a escolaridade do perfil já comprova: quem tem faculdade completa é "formado" e tem
    "graduação"; quem fez Engenharia é "engenheiro" (decisão do usuário, 2026-12-16)."""
    if not isinstance(escolaridade, Mapping):
        return ""
    nivel = str(escolaridade.get("nivel") or "")
    concluida = nivel in ("superior", "pos")
    palavras = _DA_ESCOLARIDADE.get("superior" if nivel == "pos" else nivel, "")
    if nivel == "pos":
        palavras += " pós-graduação pós-graduado pós-graduada especialização"
    if concluida and normalizar(str(escolaridade.get("curso") or "")).startswith("engenharia"):
        palavras += " engenheiro engenheira"
    return palavras


def montar_origens(curriculo_base: str, respostas: str, perfil: Mapping[str, Any]) -> Origens:
    """Junta as origens aceitas. Linhas de resposta "não" (``- X: não.``) não valem como origem:
    viram itens negados, assim como ``requisitos_que_nao_tem`` do perfil. Um "sim" mais novo sobre o
    mesmo item (``- X: sim.``) desfaz o "não": vale a resposta mais recente."""
    formulario = " ".join(v for campo in CAMPOS_DO_FORMULARIO for v in _valores(perfil.get(campo)))
    formulario += " " + palavras_da_escolaridade(perfil.get("escolaridade"))
    negados: list[str] = [str(n) for n in _valores(perfil.get("requisitos_que_nao_tem"))]
    blocos: list[BlocoDeRespostas] = []
    for rodada, linhas in _blocos_de_respostas(respostas):
        aceitas: list[str] = []
        for linha in linhas:
            if achado := _RESPOSTA_NAO.match(linha):
                negados.append(achado.group(1).strip())
                continue
            if achado := _RESPOSTA_SIM.match(linha):
                sim = normalizar(achado.group(1))
                negados = [n for n in negados if normalizar(n) != sim]
            aceitas.append(linha)
        blocos.append(BlocoDeRespostas(rodada, Vocabulario.de_texto("\n".join(aceitas))))
    return Origens(
        base=Vocabulario.de_texto(curriculo_base + "\n" + formulario),
        respostas=tuple(blocos),
        negados=tuple(dict.fromkeys(n for n in negados if n.strip())),
    )


# ---- conferência de um texto ----------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Achado:
    tipo: TipoAchado
    item: str  # o dado como aparece no texto
    onde: str  # "currículo" ou "mensagem"
    linha: str  # a linha do texto, para a pessoa entender o contexto
    rodada: str = ""  # para "so_respostas": de qual rodada de respostas veio


@dataclass(slots=True)
class ResultadoOrigem:
    achados: list[Achado] = field(default_factory=list)

    def do_tipo(self, tipo: TipoAchado) -> list[Achado]:
        return [a for a in self.achados if a.tipo == tipo]


def _linhas(texto: str) -> Iterable[str]:
    for bruta in texto.splitlines():
        linha = bruta.strip().lstrip("#>-*• ").strip()
        if linha and not (linha.startswith("<!--") and linha.endswith("-->")):
            yield linha


# Terminações de verbo ("Assumiu", "Organizei", "Atendia", "Ofereceu-se"). Só valem para a primeira
# palavra da frase, que tem maiúscula por ser a primeira, e só se a palavra seguinte não tiver
# maiúscula (assim "Excel", "Banco Modelo" ou "Itaú Unibanco" no começo da linha continuam conferidos).
_FIM_DE_VERBO = (
    "ou",
    "iu",
    "eu",
    "ei",
    "ava",
    "avam",
    "ia",
    "iam",
    "aram",
    "eram",
    "iram",
    "ando",
    "endo",
    "indo",
    "amos",
    "emos",
    "imos",
    "-se",
    "-me",
)
_INICIO_DE_FRASE = re.compile(r"(?:^|[.!?:;]\s+)$")


def _verbo_no_inicio(linha: str, achado: re.Match[str]) -> bool:
    if not _INICIO_DE_FRASE.search(linha[: achado.start()]):
        return False
    seguinte = _PALAVRA.search(linha, achado.end())
    if seguinte and seguinte.group()[0].isupper():
        return False
    return sem_acento(achado.group()).endswith(_FIM_DE_VERBO)


def _palavras_para_conferir(linha: str) -> Iterable[re.Match[str]]:
    """Palavras com cara de nome: começam com maiúscula ou são siglas. Palavras de 1 a 2 letras
    minúsculas, palavras comuns de currículo e verbos no começo da frase ficam de fora."""
    for achado in _PALAVRA.finditer(linha):
        palavra = achado.group()
        if not palavra[0].isupper() or _verbo_no_inicio(linha, achado):
            continue
        if len(palavra) <= 2 and not palavra.isupper():
            continue
        if len(palavra) == 1:
            continue
        if not palavra.isupper() and raiz(palavra) in _RAIZES_COMUNS:
            continue
        yield achado


def _contem_frase(texto_normalizado: str, frase: str) -> bool:
    return tem_frase(normalizar(frase), texto_normalizado)


def conferir_origem(
    texto: str,
    onde: str,
    origens: Origens,
    *,
    extras: Vocabulario | None = None,
    secoes_com_extras: Sequence[str] = (),
    incertos: Sequence[str] = (),
) -> ResultadoOrigem:
    """Confere um texto gerado (currículo ou mensagem).

    ``extras``: palavras aceitas além das origens (ex.: nome da empresa e cargo da vaga). Se
    ``secoes_com_extras`` for informado, valem só dentro dessas seções do markdown (ex.: "Objetivo").
    ``incertos``: requisitos da vaga que a pessoa não confirmou ter."""
    resultado = ResultadoOrigem()
    vistos: set[tuple[TipoAchado, str]] = set()
    raizes_das_secoes = {raiz(s) for s in secoes_com_extras}

    def anotar(tipo: TipoAchado, item: str, linha: str, rodada: str = "") -> None:
        chave = (tipo, normalizar(item))
        if chave not in vistos:
            vistos.add(chave)
            resultado.achados.append(Achado(tipo, item, onde, linha, rodada))

    secao = ""
    for bruta in texto.splitlines():
        if bruta.strip().startswith("## "):
            secao = bruta.strip()[3:]
        vale_aqui = not raizes_das_secoes or _secao_aceita(secao, raizes_das_secoes)
        extras_aqui = extras if vale_aqui else None
        for linha in _linhas(bruta):
            _conferir_linha(linha, origens, extras_aqui, anotar)

    normalizado = normalizar(texto)
    for negado in origens.negados:
        if _contem_frase(normalizado, negado):
            anotar("negado", negado, _linha_com(texto, negado))
    for incerto in incertos:
        if _contem_frase(normalizado, incerto):
            anotar("confirmar", incerto, _linha_com(texto, incerto))
    # parte de algo que já reprova (ex.: "RH" dentro de "rotinas de RH") não vira pergunta
    negados = [normalizar(a.item) for a in resultado.do_tipo("negado")]
    resultado.achados = [
        a
        for a in resultado.achados
        if a.tipo == "negado" or not any(_contem_frase(n, a.item) for n in negados)
    ]
    return resultado


def _secao_aceita(secao: str, raizes: set[str]) -> bool:
    return any(raiz(p) in raizes for p in _PALAVRA.findall(secao))


def _linha_com(texto: str, frase: str) -> str:
    alvo = normalizar(frase)
    return next((linha for linha in _linhas(texto) if alvo in normalizar(linha)), "")


def _conferir_linha(
    linha: str,
    origens: Origens,
    extras: Vocabulario | None,
    anotar: Callable[[TipoAchado, str, str, str], None],
) -> None:
    def situacao(achar: Callable[[Vocabulario], bool]) -> tuple[TipoAchado, str] | None:
        if achar(origens.base) or (extras is not None and achar(extras)):
            return None
        rodada = origens.rodada_de(achar)
        return ("confirmar", "") if rodada is None else ("so_respostas", rodada)

    def anotar_se_preciso(item: str, achado: tuple[TipoAchado, str] | None) -> None:
        if achado is not None:
            anotar(achado[0], item, linha, achado[1])

    for bruto in _EMAIL_OU_SITE.findall(linha):
        endereco = bruto.rstrip(".,;)")
        anotar_se_preciso(endereco, situacao(partial(_tem_endereco, endereco.lower())))
    resto = _sem_enderecos(linha).replace("**", "  ")
    for numero in _NUMERO.findall(resto):
        anotar_se_preciso(numero, situacao(partial(_tem_numero, numero)))
    # palavras vizinhas sem origem viram um dado só ("Power BI", "Transportes Rápidos")
    grupo: list[str] = []
    fim_do_grupo, do_grupo = -1, None
    for achado in _palavras_para_conferir(resto):
        estado = situacao(partial(_tem_palavra, achado.group()))
        vizinha = grupo and not resto[fim_do_grupo : achado.start()].strip() and estado == do_grupo
        if estado is not None and vizinha:
            grupo.append(achado.group())
        else:
            anotar_se_preciso(" ".join(grupo), do_grupo if grupo else None)
            grupo = [achado.group()] if estado is not None else []
            do_grupo = estado
        fim_do_grupo = achado.end()
    anotar_se_preciso(" ".join(grupo), do_grupo if grupo else None)


def _tem_endereco(endereco: str, vocabulario: Vocabulario) -> bool:
    return endereco in vocabulario.enderecos


def _tem_numero(numero: str, vocabulario: Vocabulario) -> bool:
    return numero in vocabulario.numeros


def _tem_palavra(palavra: str, vocabulario: Vocabulario) -> bool:
    return vocabulario.tem_palavra(palavra)


# ---- conferência do curriculo-base.md (escrito pelo perfilador) ------------------------------------------

SECAO_DE_CONTROLE = "Origem dos dados"  # seção de controle do perfilador: não é texto do currículo


def sem_secao(texto: str, titulo: str) -> str:
    """O Markdown sem a seção ``## titulo`` (até a próxima seção ``## ``)."""
    saida: list[str] = []
    pulando = False
    for linha in texto.splitlines():
        if linha.strip().startswith("## "):
            pulando = normalizar(linha.strip()[3:]) == normalizar(titulo)
        if not pulando:
            saida.append(linha)
    return "\n".join(saida)


TITULO_SEM_ORIGEM = "Sem origem"  # seção do conferencia-base.md lida pelo `jf.py perguntas`


def texto_da_conferencia_base(resultado: ResultadoOrigem, data: str) -> str:
    """entrada/conferencia-base.md: o que o curriculo-base.md diz sem origem no currículo original,
    nas respostas da pessoa ou no formulário."""
    confirmar = resultado.do_tipo("confirmar")
    negados = resultado.do_tipo("negado")
    so_respostas = resultado.do_tipo("so_respostas")
    situacao = "reprovado" if negados else ("confirmar" if confirmar else "aprovado")
    linhas = [
        "# Conferência do currículo base",
        "",
        "Gerado por `python jf.py conferir-base`. Regras fixas, sem IA (trava contra invenção, seção 8.2 do"
        " plano), comparando o `curriculo-base.md` com o currículo original, as respostas e o formulário.",
        "",
        f"- situação: **{situacao}**",
        f"- data: {data}",
        "",
    ]
    if negados:
        linhas += [
            "## A pessoa disse que não tem (tire do currículo base)",
            "",
            *(f'- "{a.item}". Linha: {a.linha}' for a in negados),
            "",
        ]
    if confirmar:
        linhas += [
            f"## {TITULO_SEM_ORIGEM} (a pessoa responde com python jf.py perguntas; "
            "sem confirmação, o perfilador tira do texto)",
            "",
            *(f'- "{a.item}". Linha: {a.linha}' for a in confirmar),
            "",
        ]
    if so_respostas:
        linhas += [
            "## Veio só das respostas (ok)",
            "",
            *(f'- "{a.item}" ({a.rodada})' for a in so_respostas),
            "",
        ]
    return "\n".join(linhas)
