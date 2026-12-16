"""Casos de uso do guia: o que falta fazer para a pessoa (`jf.py guia`) e as perguntas pelo terminal
(`jf.py perguntas`), sem IA. Ler a situação nunca grava nada; cada resposta é gravada na hora."""

from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import date
from typing import cast, get_args

from jobfinder.contratos import RepositorioPessoas
from jobfinder.dominio.candidatura import PASTA_CANDIDATURAS
from jobfinder.dominio.conferencia import ler_conferencia
from jobfinder.dominio.formulario import bloco_de_respostas
from jobfinder.dominio.guia import (
    RODADA_LACUNAS,
    RODADA_PERFILADOR,
    BaseConferida,
    Conferida,
    EstadoDaCandidatura,
    Pendencias,
    PerguntasFeitas,
    Requisito,
    Situacao,
    assinatura_da_analise,
    itens_entre_aspas,
    ja_respondidos,
    linhas_dos_itens,
    perfilador_pendentes,
    perguntas_da_analise,
)
from jobfinder.dominio.origem import TITULO_SEM_ORIGEM
from jobfinder.dominio.pessoa import Pessoa
from jobfinder.dominio.texto import lista_de_textos, normalizar
from jobfinder.servicos import acompanhamento, candidatura, setup
from jobfinder.servicos.filtro import ResultadoFiltro

ANALISE = "entrada/analise.md"
FEITAS = "entrada/perguntas-feitas.yml"
DIAS_PARA_FOLLOWUP = 7

Leitor = Callable[[str], str]  # mostra a pergunta e devolve o que a pessoa digitou (ex.: input)
Aviso = Callable[[str], None]


def _conferencia_base(texto: str | None, feitos: set[str]) -> tuple[BaseConferida, tuple[str, ...]]:
    """(situação, dados ainda não perguntados). ``feitos``: respondidos ou pulados (normalizados)."""
    if texto is None:
        return "", ()
    situacao, _ = ler_conferencia(texto)
    if situacao == "aprovado":
        return "aprovado", ()
    faltam = tuple(i for i in itens_entre_aspas(texto, TITULO_SEM_ORIGEM) if normalizar(i) not in feitos)
    return ("perguntar" if faltam else "refazer"), faltam


def _requisitos(resultado: ResultadoFiltro | None) -> tuple[Requisito, ...]:
    grupos: dict[str, tuple[str, int, bool]] = {}
    for nota in resultado.notas if resultado else []:
        for req in nota.incertos:
            nome, vagas, obrigatorio = grupos.get(normalizar(req.nome), (req.nome, 0, False))
            grupos[normalizar(req.nome)] = (nome, vagas + 1, obrigatorio or req.obrigatorio)
    ordem = sorted(grupos.values(), key=lambda g: (-g[1], normalizar(g[0])))
    return tuple(Requisito(nome, vagas, obrigatorio) for nome, vagas, obrigatorio in ordem)


def _candidaturas(
    repo: RepositorioPessoas, pessoa: Pessoa, hoje: date, feitos: set[str], linhas: dict[str, str]
) -> tuple[list[EstadoDaCandidatura], dict[str, tuple[str, ...]]]:
    """Estado de cada candidatura e os dados a confirmar (dado -> vagas). Grava em ``linhas`` a linha
    onde cada dado aparece."""
    estados: list[EstadoDaCandidatura] = []
    perguntas: dict[str, tuple[str, ...]] = {}
    for c in acompanhamento.ler_todas(repo, pessoa):
        estado = candidatura.estado_da_conferencia(repo, pessoa, c.pasta)
        conferencia, itens = estado.situacao, estado.a_confirmar
        # a conferência reprovada também pode ter dados a confirmar (a pessoa responde antes do redator)
        com_itens = conferencia in ("confirmar", "reprovado")
        faltam = [i for i in itens if normalizar(i) not in feitos] if com_itens else []
        for item in faltam:
            perguntas[item] = (*perguntas.get(item, ()), c.codigo)
            if item in estado.linhas:
                linhas.setdefault(item, estado.linhas[item])
        situacao = cast(Conferida, conferencia) if conferencia in get_args(Conferida) else "desatualizada"
        estados.append(
            EstadoDaCandidatura(
                codigo=c.codigo,
                tem_textos=candidatura.tem_textos(repo, pessoa, c.pasta),
                conferencia=situacao,
                a_confirmar=len(faltam),
                tem_docx=repo.existe(pessoa, f"{PASTA_CANDIDATURAS}/{c.pasta}/{candidatura.CURRICULO_DOCX}"),
                enviada=bool(c.acompanhamento.enviada_em),
                dias_sem_resposta=c.dias_sem_resposta(hoje),
                reprovadas=estado.reprovadas,
            )
        )
    return estados, perguntas


def levantar(
    repo: RepositorioPessoas,
    pessoa: Pessoa,
    resultado: ResultadoFiltro | None,
    hoje: date,
    dias: int = DIAS_PARA_FOLLOWUP,
) -> tuple[Situacao, Pendencias]:
    """Junta o que existe na pasta da pessoa e as perguntas sem resposta. ``resultado``: o filtro e as
    notas das vagas, calculados sem gravar (None se ainda não há perfil ou vagas). Não grava nada."""
    respostas = repo.ler_texto(pessoa, setup.RESPOSTAS) or ""
    feitos = ja_respondidos(respostas)
    analise = repo.ler_texto(pessoa, ANALISE)
    feitas = ler_feitas(repo, pessoa)
    perguntas = perguntas_da_analise(analise or "")
    perfilador = perfilador_pendentes(perguntas, feitas, respostas)
    texto_base = repo.ler_texto(pessoa, setup.CONFERENCIA_BASE)
    base, base_faltam = _conferencia_base(texto_base, feitos | feitas.base_puladas)
    linhas = linhas_dos_itens(texto_base or "", TITULO_SEM_ORIGEM)
    estados, a_confirmar = _candidaturas(repo, pessoa, hoje, feitos, linhas)
    prontas = candidatura.vagas_para_candidatura(repo, pessoa, resultado.notas) if resultado else []
    situacao = Situacao(
        tem_curriculo=bool(repo.curriculos(pessoa)) or repo.existe(pessoa, "entrada/curriculo.txt"),
        tem_formulario=repo.existe(pessoa, setup.FORMULARIO),
        tem_perfil=repo.existe(pessoa, "perfil.yml"),
        tem_analise=analise is not None,
        tem_curriculo_base=repo.existe(pessoa, setup.CURRICULO_BASE),
        base=base,
        tem_vagas=repo.existe(pessoa, "vagas/vagas.csv"),
        esperando_leitura=len(resultado.sem_leitura) if resultado else 0,
        boas_sem_candidatura=sum(1 for v in prontas if not v.pasta),
        candidaturas=tuple(estados),
        dias_para_followup=dias,
    )
    perfil = repo.ler_perfil(pessoa) or {}
    lacunas = tuple(
        t for t in lista_de_textos(perfil.get("pendencias")) if normalizar(t) not in feitas.lacunas
    )
    pendencias = Pendencias(
        perfilador,
        base_faltam,
        _requisitos(resultado),
        a_confirmar,
        assinatura_da_analise(perguntas),
        lacunas,
        linhas,
    )
    return situacao, pendencias


def ler_feitas(repo: RepositorioPessoas, pessoa: Pessoa) -> PerguntasFeitas:
    return PerguntasFeitas.de_dict(repo.ler_yaml(pessoa, FEITAS))


def _gravar_feitas(repo: RepositorioPessoas, pessoa: Pessoa, feitas: PerguntasFeitas) -> None:
    repo.gravar_texto(pessoa, FEITAS, feitas.para_texto())


# ---- perguntas pelo terminal -------------------------------------------------------------------------


@dataclass(slots=True)
class Respondidas:
    perfilador: int = 0
    lacunas: int = 0
    base: int = 0
    requisitos: int = 0
    confirmados: int = 0  # dados das candidaturas respondidos
    candidaturas: set[str] = field(default_factory=set)  # códigos das vagas com dado respondido
    interrompido: bool = False

    def total(self) -> int:
        return self.perfilador + self.lacunas + self.base + self.requisitos + self.confirmados


_SIM = frozenset({"s", "sim"})
_NAO = frozenset({"n", "nao"})
_PULAR = frozenset({"", "p", "pular"})


def _sim_ou_nao(ler: Leitor, avisar: Aviso, pergunta: str) -> bool | None:
    """True, False ou None (pulou). Pergunta de novo se a resposta não for sim, não ou vazia."""
    while True:
        resposta = normalizar(ler(f"{pergunta} (sim / não / Enter para pular): "))
        if resposta in _PULAR:
            return None
        if resposta in _SIM | _NAO:
            return resposta in _SIM
        avisar("Responda sim, não, ou só aperte Enter para pular.")


def _detalhes(ler: Leitor, pergunta: str) -> str:
    return " ".join(ler(f"{pergunta} (nas suas palavras; Enter para pular): ").split())


def _perfilador(
    repo: RepositorioPessoas,
    pessoa: Pessoa,
    *,
    perguntas: tuple[tuple[int, str], ...],
    analise: str,
    ler: Leitor,
    avisar: Aviso,
    hoje: date,
    feito: "Respondidas",
) -> None:
    """Perguntas abertas do perfilador. As respostas vão juntas para respostas.md (uma rodada), mesmo se a
    pessoa parar no meio. Só a resposta é gravada, nunca a pergunta (a pergunta não vale como origem).
    Cada pergunta feita (respondida ou pulada) fica registrada: na próxima vez, só as que faltaram."""
    avisar("\nPerguntas sobre o seu currículo:")
    linhas: list[str] = []
    feitas: list[int] = []
    try:
        for numero, pergunta in perguntas:
            avisar(f"\n{numero}. {pergunta}")
            if resposta := " ".join(ler("Resposta (Enter para pular): ").split()):
                linhas.append(f"{numero}. {resposta}")
                feito.perfilador += 1
            feitas.append(numero)
    finally:
        if linhas:
            atual = repo.ler_texto(pessoa, setup.RESPOSTAS) or setup.CABECALHO_RESPOSTAS
            bloco = bloco_de_respostas(hoje.isoformat(), RODADA_PERFILADOR, "\n".join(linhas))
            repo.gravar_texto(pessoa, setup.RESPOSTAS, atual.rstrip("\n") + "\n" + bloco)
        if feitas:
            antes = ler_feitas(repo, pessoa)
            ja = antes.perfilador if antes.analise == analise else frozenset()
            _gravar_feitas(repo, pessoa, replace(antes, analise=analise, perfilador=ja | set(feitas)))


def _lacunas(
    repo: RepositorioPessoas,
    pessoa: Pessoa,
    *,
    lacunas: tuple[str, ...],
    ler: Leitor,
    avisar: Aviso,
    hoje: date,
    feito: "Respondidas",
) -> None:
    """O que o perfilador anotou como pendência (o que ainda falta saber). Como nas perguntas do
    perfilador, só a resposta vai para respostas.md, nunca o texto da pendência."""
    avisar("\nAinda falta saber isto para o seu currículo:")
    linhas: list[str] = []
    feitas: set[str] = set()
    try:
        for lacuna in lacunas:
            avisar(f"\n- {lacuna}")
            if resposta := " ".join(ler("Resposta (Enter para pular): ").split()):
                linhas.append(f"- {resposta}")
                feito.lacunas += 1
            feitas.add(normalizar(lacuna))
    finally:
        if linhas:
            atual = repo.ler_texto(pessoa, setup.RESPOSTAS) or setup.CABECALHO_RESPOSTAS
            bloco = bloco_de_respostas(hoje.isoformat(), RODADA_LACUNAS, "\n".join(linhas))
            repo.gravar_texto(pessoa, setup.RESPOSTAS, atual.rstrip("\n") + "\n" + bloco)
        if feitas:
            antes = ler_feitas(repo, pessoa)
            _gravar_feitas(repo, pessoa, replace(antes, lacunas=antes.lacunas | feitas))


def _confirmar(
    repo: RepositorioPessoas,
    pessoa: Pessoa,
    *,
    item: str,
    vagas: tuple[str, ...],
    ler: Leitor,
    avisar: Aviso,
    hoje: date,
    linha: str = "",
) -> bool:
    """Um dado sem origem. Devolve se a pessoa respondeu."""
    if linha:
        avisar(f"  No texto: {linha}")
    tem = _sim_ou_nao(ler, avisar, f'Está certo dizer "{item}" no currículo?')
    if tem is None:
        return False
    detalhes = _detalhes(ler, "Onde e quando?") if tem else ""
    tirados = candidatura.confirmar(
        repo, pessoa, item, sim=tem, detalhes=detalhes, hoje=hoje, vaga=vagas[0] if vagas else ""
    )
    if not tem:
        tirados += sum(candidatura.tirar_dado(repo, pessoa, item, v) for v in vagas[1:])
        if tirados:
            avisar(f'  "{item}" saiu de {tirados} item(ns) de lista do currículo.')
    return True


def _requisitos_incertos(
    repo: RepositorioPessoas,
    pessoa: Pessoa,
    *,
    requisitos: tuple[Requisito, ...],
    ler: Leitor,
    avisar: Aviso,
    hoje: date,
    feito: "Respondidas",
) -> None:
    """Requisitos que as vagas pedem e a pessoa ainda não disse se tem (gravados como `responder`)."""
    avisar("\nAs vagas pedem isto, e ainda não sei se você tem:")
    for req in requisitos:
        tipo = "obrigatório em pelo menos uma" if req.obrigatorio else "desejável"
        avisar(f"\n{req.nome}: {req.vagas} vaga(s), {tipo}.")
        tem = _sim_ou_nao(ler, avisar, "Você tem?")
        if tem is None:
            continue
        detalhes = _detalhes(ler, "Onde aprendeu ou usou, e quando?") if tem else ""
        setup.responder(repo, pessoa, req.nome, tem=tem, detalhes=detalhes, hoje=hoje)
        feito.requisitos += 1


def fazer_perguntas(
    repo: RepositorioPessoas,
    pessoa: Pessoa,
    *,
    pendencias: Pendencias,
    ler: Leitor,
    avisar: Aviso,
    hoje: date,
) -> Respondidas:
    """Faz no terminal todas as perguntas pendentes e grava cada resposta na hora (as mesmas gravações de
    `responder` e `confirmar`). Enter pula. Se a pessoa parar (Ctrl+C ou fim da entrada), o que já foi
    respondido fica gravado."""
    feito = Respondidas()
    try:
        if pendencias.perfilador:
            _perfilador(
                repo,
                pessoa,
                perguntas=pendencias.perfilador,
                analise=pendencias.analise,
                ler=ler,
                avisar=avisar,
                hoje=hoje,
                feito=feito,
            )
        if pendencias.lacunas:
            _lacunas(repo, pessoa, lacunas=pendencias.lacunas, ler=ler, avisar=avisar, hoje=hoje, feito=feito)
        if pendencias.base:
            avisar("\nO currículo base diz isto, mas não achei no seu currículo nem nas suas respostas:")
        for item in pendencias.base:
            linha = pendencias.linhas.get(item, "")
            if _confirmar(repo, pessoa, item=item, vagas=(), ler=ler, avisar=avisar, hoje=hoje, linha=linha):
                feito.base += 1
            else:  # pulou: não pergunta de novo; o perfilador tira do texto o que não foi confirmado
                antes = ler_feitas(repo, pessoa)
                _gravar_feitas(
                    repo, pessoa, replace(antes, base_puladas=antes.base_puladas | {normalizar(item)})
                )
        if pendencias.requisitos:
            _requisitos_incertos(
                repo, pessoa, requisitos=pendencias.requisitos, ler=ler, avisar=avisar, hoje=hoje, feito=feito
            )
        if pendencias.candidaturas:
            avisar("\nO currículo de uma vaga diz isto, mas não achei no currículo base nem nas respostas:")
        for item, vagas in pendencias.candidaturas.items():
            avisar(f"\nVaga(s): {', '.join(vagas)}")
            linha = pendencias.linhas.get(item, "")
            if _confirmar(
                repo, pessoa, item=item, vagas=vagas, ler=ler, avisar=avisar, hoje=hoje, linha=linha
            ):
                feito.confirmados += 1
                feito.candidaturas.update(vagas)
    except (EOFError, KeyboardInterrupt):
        feito.interrompido = True
    return feito
