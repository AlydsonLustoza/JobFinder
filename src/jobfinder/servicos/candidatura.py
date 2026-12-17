"""Casos de uso da fase 4 feitos por script: preparar a candidatura, conferir os textos do redator,
gravar as confirmações da pessoa e gerar o DOCX. A IA (redator) só escreve corpo.md e mensagem.md."""

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date
from typing import Any

from jobfinder.contratos import ArmazemDeVagas, Corretor, EscritorDeDocx, RepositorioPessoas
from jobfinder.dominio.candidatura import (
    PASTA_CANDIDATURAS,
    DadosDaCandidatura,
    dados_do_geral,
    ler_dados,
    montar_dados,
    texto_da_vaga,
    texto_do_geral,
)
from jobfinder.dominio.conferencia import (
    TITULO_CONFIRMAR,
    Conferencia,
    ProblemaPortugues,
    aplicar_correcoes,
    assinatura,
    conferir_textos,
    contar_reprovadas,
    correcoes_seguras,
    dados_conferidos,
    ler_conferencia,
    ler_reprovadas,
    texto_da_conferencia,
    tirar_dado_negado,
)
from jobfinder.dominio.curriculo_fixo import montar_curriculo, partes_fixas
from jobfinder.dominio.curriculo_md import ler_markdown, texto_simples
from jobfinder.dominio.erros import CorretorIndisponivel, EntradaInvalida
from jobfinder.dominio.formulario import bloco_de_respostas
from jobfinder.dominio.guia import itens_entre_aspas, linhas_dos_itens
from jobfinder.dominio.nota import Nota, ler_avaliacao, nome_do_arquivo, saberes_de
from jobfinder.dominio.origem import montar_origens
from jobfinder.dominio.pessoa import Pessoa
from jobfinder.servicos.setup import CABECALHO_RESPOSTAS, RESPOSTAS

CURRICULO_BASE = "curriculo-base.md"
VAGA_MD, VAGA_JSON = "vaga.md", "vaga.json"
CURRICULO_MD, MENSAGEM_MD = "curriculo.md", "mensagem.md"
CORPO_MD = "corpo.md"  # parte do currículo escrita pelo redator; o script junta as partes fixas
CONFERENCIA_MD, CURRICULO_DOCX = "conferencia.md", "curriculo.docx"


@dataclass(frozen=True, slots=True)
class VagaParaCandidatura:
    codigo: str
    nota: Nota
    pasta: str  # pasta da candidatura, se já foi preparada


def _ordem(nota: Nota) -> tuple[int, str]:
    return (-(nota.valor or 0), nota.vaga.titulo.lower())


def vagas_para_candidatura(
    repo: RepositorioPessoas, pessoa: Pessoa, notas: Sequence[Nota]
) -> list[VagaParaCandidatura]:
    """Vagas boas (nota acima de 60), a maior nota primeiro, dizendo quais já têm pasta de candidatura."""
    pastas = repo.pastas(pessoa, PASTA_CANDIDATURAS)
    saida: list[VagaParaCandidatura] = []
    for nota in sorted(notas, key=_ordem):
        if nota.boa:
            codigo = nome_do_arquivo(nota.vaga.id)
            pasta = next((p for p in pastas if p == codigo or p.endswith(f"-{codigo}")), "")
            saida.append(VagaParaCandidatura(codigo, nota, pasta))
    return saida


def _achar_nota(notas: Sequence[Nota], alvo: str) -> Nota:
    alvo = alvo.strip()
    for nota in notas:
        if alvo in (nome_do_arquivo(nota.vaga.id), nota.vaga.link, nota.vaga.id):
            return nota
    raise EntradaInvalida(
        f"Vaga não encontrada entre as vagas lidas pela IA: {alvo!r}. "
        "Veja os códigos das vagas boas (nota acima de 60) com: python jf.py preparar"
    )


def preparar(
    repo: RepositorioPessoas,
    pessoa: Pessoa,
    armazem: ArmazemDeVagas,
    notas: Sequence[Nota],
    *,
    perfil: Mapping[str, Any],
    respondidos: Mapping[str, Any],
    alvo: str,
    hoje: date,
    forcar: bool = False,
) -> DadosDaCandidatura:
    """Cria candidaturas/<pasta>/ com vaga.md (para o redator) e vaga.json (para os scripts).
    Só vagas boas (nota acima de 60), a menos que ``forcar``. Nunca apaga o que o redator já escreveu."""
    nota = _achar_nota(notas, alvo)
    if nota.descarte:
        raise EntradaInvalida("Essa vaga foi descartada pelos filtros: " + "; ".join(nota.descarte))
    if not nota.boa and not forcar:
        situacao = (
            f"com nota {nota.valor}" if nota.valor is not None else f"sem nota (status '{nota.status}')"
        )
        raise EntradaInvalida(
            f"A vaga está {situacao}. Só vagas com nota acima de 60 seguem para a candidatura. "
            "Se a pessoa quiser mesmo assim, use: python jf.py preparar <código> --forcar"
        )
    codigo = nome_do_arquivo(nota.vaga.id)
    lidas = armazem.ler_avaliacoes()
    ia = ler_avaliacao(lidas.get(codigo), f"vagas/avaliacao/{codigo}.json")
    dados = montar_dados(codigo, nota, ia, saberes_de(perfil, respondidos), hoje.isoformat())
    existente = next((p for p in repo.pastas(pessoa, PASTA_CANDIDATURAS) if p.endswith(f"-{codigo}")), None)
    if existente:  # o título da vaga pode ter mudado: a pasta continua a mesma
        dados = replace(dados, pasta=existente)
    pasta = f"{PASTA_CANDIDATURAS}/{dados.pasta}"
    repo.gravar_texto(pessoa, f"{pasta}/{VAGA_MD}", texto_da_vaga(dados))
    repo.gravar_texto(
        pessoa, f"{pasta}/{VAGA_JSON}", json.dumps(dados.para_dict(), ensure_ascii=False, indent=2)
    )
    return dados


def preparar_geral(
    repo: RepositorioPessoas, pessoa: Pessoa, cargos: Sequence[str], hoje: date
) -> DadosDaCandidatura:
    """Cria candidaturas/geral/ (vaga.md e vaga.json) para o currículo geral, sem vaga. Nunca apaga o que
    o redator já escreveu."""
    dados = dados_do_geral(cargos, hoje.isoformat())
    pasta = f"{PASTA_CANDIDATURAS}/{dados.pasta}"
    repo.gravar_texto(pessoa, f"{pasta}/{VAGA_MD}", texto_do_geral(cargos, hoje.isoformat()))
    repo.gravar_texto(
        pessoa, f"{pasta}/{VAGA_JSON}", json.dumps(dados.para_dict(), ensure_ascii=False, indent=2)
    )
    return dados


# ---- candidatura já preparada -----------------------------------------------------------------------


def achar_candidatura(repo: RepositorioPessoas, pessoa: Pessoa, alvo: str) -> str:
    """Nome da pasta da candidatura, pelo código da vaga ou pelo nome da pasta."""
    alvo = alvo.strip().strip("/\\").split("/")[-1].split("\\")[-1]
    achados = [
        p for p in repo.pastas(pessoa, PASTA_CANDIDATURAS) if alvo and (p == alvo or p.endswith(f"-{alvo}"))
    ]
    if not achados:
        raise EntradaInvalida(
            f"Candidatura não encontrada: {alvo!r}. Prepare antes com: python jf.py preparar <código da vaga>"
        )
    if len(achados) > 1:
        raise EntradaInvalida(f"Mais de uma candidatura combina com {alvo!r}: {', '.join(achados)}.")
    return achados[0]


def ler_candidatura(repo: RepositorioPessoas, pessoa: Pessoa, pasta: str) -> DadosDaCandidatura:
    relativo = f"{PASTA_CANDIDATURAS}/{pasta}/{VAGA_JSON}"
    texto = repo.ler_texto(pessoa, relativo)
    if texto is None:
        raise EntradaInvalida(f"Falta {relativo}. Rode de novo: python jf.py preparar <código da vaga>")
    try:
        conteudo = json.loads(texto)
    except json.JSONDecodeError as e:
        raise EntradaInvalida(
            f"{relativo} está com o formato errado. Rode de novo: python jf.py preparar"
        ) from e
    return ler_dados(conteudo, relativo)


def _ler_obrigatorio(repo: RepositorioPessoas, pessoa: Pessoa, relativo: str, dica: str) -> str:
    texto = repo.ler_texto(pessoa, relativo)
    if texto is None or not texto.strip():
        raise EntradaInvalida(f"Falta {relativo}. {dica}")
    return texto


def _curriculo_montado(repo: RepositorioPessoas, pessoa: Pessoa, base: str) -> tuple[str, bool]:
    """O currículo da candidatura, sem gravar nada. Se o redator escreveu corpo.md, junta as partes fixas
    (cabeçalho, Formação, Idiomas). Devolve (texto, veio do corpo.md). Candidaturas antigas, sem
    corpo.md, usam o curriculo.md escrito inteiro pelo redator."""
    corpo = repo.ler_texto(pessoa, f"{base}/{CORPO_MD}")
    if corpo is None or not corpo.strip():
        dica = "O redator (IA) ainda não escreveu os textos: rode /apply."
        return _ler_obrigatorio(repo, pessoa, f"{base}/{CURRICULO_MD}", dica), False
    fixas = partes_fixas(repo.ler_texto(pessoa, CURRICULO_BASE) or "", repo.ler_perfil(pessoa) or {})
    return montar_curriculo(corpo, fixas), True


def _curriculo_atual(repo: RepositorioPessoas, pessoa: Pessoa, base: str) -> tuple[str, bool]:
    """Como ``_curriculo_montado``, mas grava o curriculo.md montado do corpo.md."""
    curriculo, do_corpo = _curriculo_montado(repo, pessoa, base)
    if do_corpo and repo.ler_texto(pessoa, f"{base}/{CURRICULO_MD}") != curriculo:
        repo.gravar_texto(pessoa, f"{base}/{CURRICULO_MD}", curriculo)
    return curriculo, do_corpo


@dataclass(frozen=True, slots=True)
class EstadoDaConferencia:
    situacao: str  # "" = não conferido; "desatualizada" = o texto mudou depois (ou não dá para montar)
    a_confirmar: list[str]
    reprovadas: int  # versões do texto já reprovadas (rodadas do redator)
    linhas: dict[str, str] = field(default_factory=dict)  # dado a confirmar -> linha onde aparece


def estado_da_conferencia(repo: RepositorioPessoas, pessoa: Pessoa, pasta: str) -> EstadoDaConferencia:
    """Situação da conferência, dados a confirmar e rodadas já reprovadas, sem gravar nada."""
    base = f"{PASTA_CANDIDATURAS}/{pasta}"
    conferencia = repo.ler_texto(pessoa, f"{base}/{CONFERENCIA_MD}")
    if conferencia is None:
        return EstadoDaConferencia("", [], 0)
    situacao, marca = ler_conferencia(conferencia)
    reprovadas = ler_reprovadas(conferencia)
    try:
        curriculo, _ = _curriculo_montado(repo, pessoa, base)
        vaga = dados_conferidos(ler_candidatura(repo, pessoa, pasta))
    except EntradaInvalida:
        return EstadoDaConferencia("desatualizada", [], reprovadas)
    if marca != assinatura(curriculo, repo.ler_texto(pessoa, f"{base}/{MENSAGEM_MD}") or "", vaga):
        return EstadoDaConferencia("desatualizada", [], reprovadas)
    return EstadoDaConferencia(
        situacao,
        itens_entre_aspas(conferencia, TITULO_CONFIRMAR),
        reprovadas,
        linhas_dos_itens(conferencia, TITULO_CONFIRMAR),
    )


def tem_textos(repo: RepositorioPessoas, pessoa: Pessoa, pasta: str) -> bool:
    base = f"{PASTA_CANDIDATURAS}/{pasta}"
    return any((repo.ler_texto(pessoa, f"{base}/{nome}") or "").strip() for nome in (CORPO_MD, CURRICULO_MD))


def _portugues(
    corretor: Corretor, curriculo: str, mensagem: str
) -> tuple[list[ProblemaPortugues] | None, str]:
    try:
        problemas = [
            replace(p, onde="currículo") for p in corretor.verificar(texto_simples(ler_markdown(curriculo)))
        ]
        problemas += [
            replace(p, onde="mensagem") for p in corretor.verificar(texto_simples(ler_markdown(mensagem)))
        ]
    except CorretorIndisponivel as e:
        return None, str(e)
    return problemas, ""


def conferir(
    repo: RepositorioPessoas, pessoa: Pessoa, alvo: str, corretor: Corretor, hoje: date
) -> tuple[str, Conferencia]:
    """Roda as checagens fixas e grava conferencia.md. Devolve (pasta, conferência).
    Antes, monta o curriculo.md a partir do corpo.md do redator e das partes fixas. Erro de acento com
    uma só correção possível é corrigido aqui mesmo (no corpo.md, ou no curriculo.md antigo, e no
    mensagem.md), sem chamar o redator de novo (aparece nos avisos do conferencia.md)."""
    pasta = achar_candidatura(repo, pessoa, alvo)
    dados = ler_candidatura(repo, pessoa, pasta)
    base = f"{PASTA_CANDIDATURAS}/{pasta}"
    dica = "O redator (IA) ainda não escreveu os textos: rode /apply."
    curriculo, do_corpo = _curriculo_atual(repo, pessoa, base)
    mensagem = _ler_obrigatorio(repo, pessoa, f"{base}/{MENSAGEM_MD}", dica)
    curriculo_base = _ler_obrigatorio(repo, pessoa, CURRICULO_BASE, "Rode o /setup antes.")
    respostas = repo.ler_texto(pessoa, RESPOSTAS) or ""
    origens = montar_origens(curriculo_base, respostas, repo.ler_perfil(pessoa) or {})
    portugues, erro = _portugues(corretor, curriculo, mensagem)
    resultado = conferir_textos(
        dados,
        curriculo,
        mensagem,
        origens,
        portugues=portugues,
        portugues_erro=erro,
        curriculo_base=curriculo_base,
        respostas=respostas,
    )
    correcoes = correcoes_seguras(resultado.portugues)
    if correcoes:
        do_redator = f"{base}/{CORPO_MD if do_corpo else CURRICULO_MD}"
        texto = repo.ler_texto(pessoa, do_redator) or ""
        repo.gravar_texto(pessoa, do_redator, aplicar_correcoes(texto, correcoes))
        mensagem = aplicar_correcoes(mensagem, correcoes)
        repo.gravar_texto(pessoa, f"{base}/{MENSAGEM_MD}", mensagem)
        curriculo, _ = _curriculo_atual(repo, pessoa, base)
        portugues, erro = _portugues(corretor, curriculo, mensagem)
        resultado = conferir_textos(
            dados,
            curriculo,
            mensagem,
            origens,
            portugues=portugues,
            portugues_erro=erro,
            curriculo_base=curriculo_base,
            respostas=respostas,
        )
        resultado.corrigidos = tuple(f"{a} -> {b}" for a, b in correcoes.items())
    resultado.reprovadas = contar_reprovadas(repo.ler_texto(pessoa, f"{base}/{CONFERENCIA_MD}"), resultado)
    repo.gravar_texto(pessoa, f"{base}/{CONFERENCIA_MD}", texto_da_conferencia(resultado, hoje.isoformat()))
    return pasta, resultado


def confirmar(
    repo: RepositorioPessoas,
    pessoa: Pessoa,
    item: str,
    *,
    sim: bool,
    detalhes: str,
    hoje: date,
    vaga: str = "",
) -> int:
    """Grava em respostas.md a resposta da pessoa sobre um dado do texto gerado que não tinha origem.
    "sim": o dado passa a ter origem. "não": o dado vira proibido e o texto precisa ser corrigido; com
    ``vaga``, o script já tira o dado dos itens curtos de lista do corpo.md (ou do curriculo.md antigo;
    frases ficam para o redator). Devolve quantas vezes o dado saiu do currículo."""
    item = " ".join(item.split())
    if not item:
        raise EntradaInvalida('Diga qual é o dado (ex.: "SAP").')
    detalhe = " ".join(detalhes.split())
    linha = f"- {item}: {'sim' if sim else 'não'}." + (f" {detalhe}" if detalhe else "")
    rodada = "confirmação de dado do currículo" + (f" (vaga {vaga})" if vaga else "")
    atual = repo.ler_texto(pessoa, RESPOSTAS) or CABECALHO_RESPOSTAS
    repo.gravar_texto(
        pessoa, RESPOSTAS, atual.rstrip("\n") + "\n" + bloco_de_respostas(hoje.isoformat(), rodada, linha)
    )
    return 0 if sim or not vaga else tirar_dado(repo, pessoa, item, vaga)


def tirar_dado(repo: RepositorioPessoas, pessoa: Pessoa, item: str, vaga: str) -> int:
    """Tira um dado negado pela pessoa dos itens curtos de lista do corpo.md (ou do curriculo.md antigo)
    da candidatura. Devolve quantas vezes ele saiu."""
    try:
        base = f"{PASTA_CANDIDATURAS}/{achar_candidatura(repo, pessoa, vaga)}"
    except EntradaInvalida:
        return 0
    relativo = (
        f"{base}/{CORPO_MD}" if repo.ler_texto(pessoa, f"{base}/{CORPO_MD}") else f"{base}/{CURRICULO_MD}"
    )
    curriculo = repo.ler_texto(pessoa, relativo)
    if not curriculo:
        return 0
    novo, tirados = tirar_dado_negado(curriculo, item)
    if tirados:
        repo.gravar_texto(pessoa, relativo, novo)
    return tirados


def gerar_docx(
    repo: RepositorioPessoas, pessoa: Pessoa, alvo: str, escritor: EscritorDeDocx
) -> tuple[str, list[str]]:
    """Gera curriculo.docx a partir do curriculo.md (montado de novo, se houver corpo.md). Devolve
    (caminho relativo, avisos). Avisa (sem impedir) se o texto não foi aprovado na conferência ou mudou
    depois dela."""
    pasta = achar_candidatura(repo, pessoa, alvo)
    base = f"{PASTA_CANDIDATURAS}/{pasta}"
    curriculo, _ = _curriculo_atual(repo, pessoa, base)
    mensagem = repo.ler_texto(pessoa, f"{base}/{MENSAGEM_MD}") or ""
    avisos: list[str] = []
    conferencia = repo.ler_texto(pessoa, f"{base}/{CONFERENCIA_MD}")
    if conferencia is None:
        avisos.append("o texto ainda não passou pela conferência (python jf.py conferir)")
    else:
        situacao, marca = ler_conferencia(conferencia)
        if marca != assinatura(curriculo, mensagem, dados_conferidos(ler_candidatura(repo, pessoa, pasta))):
            avisos.append(
                "o currículo, a mensagem ou os dados da vaga mudaram depois da conferência: "
                "rode python jf.py conferir de novo"
            )
        elif situacao != "aprovado":
            avisos.append(f"a conferência não aprovou o texto (situação: {situacao}); veja conferencia.md")
    blocos = ler_markdown(curriculo)
    relativo = f"{base}/{CURRICULO_DOCX}"
    escritor(blocos, repo.caminho(pessoa, relativo), pessoa.nome)
    return relativo, avisos
