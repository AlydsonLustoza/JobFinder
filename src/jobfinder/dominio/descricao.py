"""O que o script tira da descrição de uma vaga sem precisar da IA (seções 8.1 e 10 do plano):
texto enxuto para o leitor-vagas, clareza da vaga (0 a 10) e se a empresa é identificada."""

import re
from collections.abc import Sequence

from jobfinder.dominio.filtros import EMPRESA_OCULTA, salario_informado
from jobfinder.dominio.texto import normalizar
from jobfinder.dominio.vaga import Vaga

# ---- texto enxuto ---------------------------------------------------------------------------------------

# Emojis e outros símbolos gráficos: não mudam o sentido e gastam tokens.
_SIMBOLOS = re.compile("[\U0001f000-\U0001faff☀-➿⬀-⯿⌀-⏿️‍←-⇿■-◿]")
# Frase termina em . ; ! ? seguido de espaço ou de maiúscula (a página da Gupy cola as frases), ou começa
# com um marcador de lista (·, •). "R$ 1.800" e "rh@empresa.com.br" não são cortados.
_FIM_DE_FRASE = re.compile(r"(?<=[.;!?])\s+|(?<=[.;!?])(?=[A-ZÀ-Ý])|\s*[·•]\s*")

# Frases só sobre benefícios ou sobre a cultura da empresa não ajudam a ler requisitos, cargo, exigências
# nem golpe. Saem, a menos que também falem de algo que importa (palavras de _IMPORTA).
_BENEFICIOS = (
    "vale refeicao", "vale-refeicao", "vale alimentacao", "vale-alimentacao", "vale transporte",
    "vale-transporte", "plano de saude", "plano odontologico", "assistencia medica",
    "assistencia odontologica", "seguro de vida", "gympass", "wellhub", "totalpass", "day off", "auxilio",
    "participacao nos lucros", "plr", "previdencia privada", "convenio", "cesta basica", "desconto",
    "licenca maternidade", "licenca paternidade", "academia", "beneficios",
)  # fmt: skip
_CULTURA = (
    "somos", "nossa missao", "nossos valores", "nossa cultura", "great place to work", "gptw", "fundada",
    "de mercado", "diversidade", "inclus", "todas as pessoas", "independente de", "orgulho", "proposito",
    "jeito de ser", "venha fazer parte", "faca parte", "junte-se", "time incrivel", "melhores empresas",
    "apaixonad", "incentivo educacional", "universidade corporativa", "cafe da manha", "clima de trabalho",
    "pra gente", "para a gente",
)  # fmt: skip
_IMPORTA = (
    "requisit", "experiencia", "conhecimento", "necessari", "obrigatori", "desejavel", "diferencial",
    "presencial", "remot", "hibrid", "home office", "horario", "escala", "jornada", "turno", "local",
    "endereco", "cidade", "salario", "remuneracao", "deslocamento", "carro", "cnh", "disponibilidade",
    "ingles", "espanhol", "escolaridade", "ensino", "formacao", "graduacao", "cursando", "curso", "pcd",
    "deficiencia", "clt", "pj", "estagio", "contrato", "pagamento", "taxa", "whatsapp", "atividade",
    "responsab", "atribuic",
)  # fmt: skip


def _so_enfeite(frase: str) -> bool:
    texto = normalizar(frase)
    if any(p in texto for p in _IMPORTA):
        return False
    return any(p in texto for p in _BENEFICIOS) or any(p in texto for p in _CULTURA)


# Títulos fixos da página da Gupy. Entre eles ficam as tarefas e os requisitos, que nunca são cortados
# (ex.: "Atender beneficiários do plano de saúde" é tarefa, não benefício).
_INICIO_PROTEGIDO = re.compile(r"responsabilidades e atribui[cç][oõ]es", re.IGNORECASE)
_FIM_PROTEGIDO = re.compile(r"informa[cç][oõ]es adicionais", re.IGNORECASE)


def _sem_enfeites(trecho: str) -> str:
    frases = [" ".join(f.split()) for f in _FIM_DE_FRASE.split(trecho)]
    return " ".join(f for f in frases if f and not _so_enfeite(f))


def enxugar(descricao: str) -> str:
    """Texto da vaga para o leitor-vagas, sem emojis. Na Gupy, a parte entre "Responsabilidades e
    atribuições" e "Informações adicionais" (tarefas e requisitos) fica inteira; antes e depois dela saem
    as frases que só falam de benefícios ou da cultura da empresa. Sem esses títulos (99jobs, link
    colado), nenhuma frase sai: só os emojis."""
    texto = " ".join(_SIMBOLOS.sub(" ", descricao).split())
    inicio = _INICIO_PROTEGIDO.search(texto)
    fim = _FIM_PROTEGIDO.search(texto, inicio.end()) if inicio else None
    if not inicio or not fim:
        return texto
    partes = (
        _sem_enfeites(texto[: inicio.start()]),
        texto[inicio.start() : fim.start()].strip(),
        _sem_enfeites(texto[fim.start() :]),
    )
    return " ".join(p for p in partes if p)


# ---- clareza ----------------------------------------------------------------------------------------------

CLAREZA_MAXIMA = 10
# Cada item que a vaga explica conta igual (decisão de 2026-12-16: a clareza saiu da IA).
_ITENS_DE_CLAREZA: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("tarefas", ("atividades", "responsabilidades", "atribuicoes", "voce vai", "voce ira", "suas funcoes")),
    ("requisitos", ("requisitos", "qualificacoes", "buscamos", "esperamos", "necessario", "experiencia")),
    ("horário", ("horario", "jornada", "escala", "segunda a sexta", "turno", "carga horaria")),
    ("benefícios", ("beneficios", "vale refeicao", "vale alimentacao", "vale transporte", "plano de saude")),
    ("salário", ("salario", "remuneracao", "r$")),
    ("local", ("local de trabalho", "endereco", "home office", "remoto", "presencial", "hibrido")),
    ("contrato", ("clt", "pj", "estagio", "temporario", "efetivo", "carteira assinada")),
)


def itens_explicados(vaga: Vaga) -> list[str]:
    """Quais itens (tarefas, requisitos, horário, benefícios, salário, local, contrato) a vaga explica,
    pelos campos do site ou pelo texto."""
    texto = normalizar(f"{vaga.titulo} {vaga.descricao}")
    pelos_campos = {
        "salário": salario_informado(vaga) is not None,
        "local": bool(vaga.cidade or vaga.modalidade == "remoto"),
        "contrato": bool(vaga.contrato),
    }
    return [
        nome
        for nome, palavras in _ITENS_DE_CLAREZA
        if pelos_campos.get(nome) or any(p in texto for p in palavras)
    ]


def clareza(vaga: Vaga) -> int:
    """Clareza de 0 a 10: a parte dos itens de _ITENS_DE_CLAREZA que a vaga explica."""
    return round(CLAREZA_MAXIMA * len(itens_explicados(vaga)) / len(_ITENS_DE_CLAREZA))


# ---- empresa ----------------------------------------------------------------------------------------------


def empresa_identificada(vaga: Vaga, alertas_do_filtro: Sequence[str] = ()) -> bool:
    """A vaga diz qual empresa contrata (nome real, não vazio nem "não divulgada")?"""
    nome = normalizar(vaga.empresa)
    if not nome or any(p in nome for p in EMPRESA_OCULTA):
        return False
    return not any(a.startswith("empresa não") for a in alertas_do_filtro)
