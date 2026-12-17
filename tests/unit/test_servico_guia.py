"""Guia e perguntas pelo terminal: situação levantada sem gravar nada e respostas gravadas na hora."""

from collections.abc import Iterator
from datetime import date
from pathlib import Path

from jobfinder.dominio.guia import Pendencias, Requisito, Situacao
from jobfinder.dominio.lista_vagas import LinhaVaga
from jobfinder.dominio.pessoa import Pessoa
from jobfinder.infra.repositorio_pessoas import RepositorioPessoasArquivos
from jobfinder.servicos import candidatura, filtro, guia
from tests.conftest import ArmazemEmMemoria
from tests.unit.test_nota import HOJE, PERFIL
from tests.unit.test_servico_candidatura import (
    CODIGO,
    CURRICULO,
    MENSAGEM,
    CorretorFalso,
    ambiente,  # noqa: F401 (fixture)
    preparar,
)

Ambiente = tuple[RepositorioPessoasArquivos, Pessoa, ArmazemEmMemoria]


def levantar(amb: Ambiente) -> tuple[Situacao, Pendencias]:
    repo, pessoa, armazem = amb
    return guia.levantar(repo, pessoa, filtro.avaliar_sem_gravar(armazem, PERFIL, HOJE), HOJE)


class Conversa:
    """Respostas digitadas em ordem; acabou a lista, é como se a pessoa fechasse a entrada (EOF)."""

    def __init__(self, *respostas: str) -> None:
        self.respostas: Iterator[str] = iter(respostas)
        self.perguntas: list[str] = []
        self.avisos: list[str] = []

    def ler(self, pergunta: str) -> str:
        self.perguntas.append(pergunta)
        try:
            return next(self.respostas)
        except StopIteration:
            raise EOFError from None

    def avisar(self, texto: str) -> None:
        self.avisos.append(texto)


def perguntar(amb: Ambiente, pendencias: Pendencias, conversa: Conversa) -> guia.Respondidas:
    repo, pessoa, _ = amb
    return guia.fazer_perguntas(
        repo, pessoa, pendencias=pendencias, ler=conversa.ler, avisar=conversa.avisar, hoje=HOJE
    )


def respostas(pessoa: Pessoa) -> str:
    return (pessoa.pasta / "entrada" / "respostas.md").read_text(encoding="utf-8")


def test_situacao_das_vagas_e_candidaturas(ambiente: Ambiente) -> None:  # noqa: F811
    repo, pessoa, armazem = ambiente
    situacao, pendencias = levantar(ambiente)
    assert armazem.lista == [] and armazem.perguntas == ""  # nada foi gravado
    assert situacao.tem_curriculo_base and not situacao.tem_analise and not situacao.tem_vagas
    assert situacao.boas_sem_candidatura == 1 and situacao.candidaturas == ()
    assert pendencias.requisitos == (Requisito("SAP", 1, True),)
    assert guia.levantar(repo, pessoa, None, HOJE)[1].requisitos == ()

    dados = preparar(ambiente)
    situacao, _ = levantar(ambiente)
    assert situacao.boas_sem_candidatura == 0
    (estado,) = situacao.candidaturas
    assert (estado.codigo, estado.tem_textos, estado.conferencia) == (CODIGO, False, "")

    pasta = pessoa.pasta / "candidaturas" / dados.pasta
    (pasta / "curriculo.md").write_text(CURRICULO + "- SAP\n", encoding="utf-8")
    (pasta / "mensagem.md").write_text(MENSAGEM, encoding="utf-8")
    candidatura.conferir(repo, pessoa, CODIGO, CorretorFalso(), HOJE)
    situacao, pendencias = levantar(ambiente)
    (estado,) = situacao.candidaturas
    assert (estado.conferencia, estado.a_confirmar, estado.tem_docx) == ("confirmar", 1, False)
    assert pendencias.candidaturas == {"SAP": (CODIGO,)}

    # o texto mudou depois da conferência: precisa conferir de novo, e a pergunta antiga some
    (pasta / "curriculo.md").write_text(CURRICULO, encoding="utf-8")
    situacao, pendencias = levantar(ambiente)
    assert situacao.candidaturas[0].conferencia == "desatualizada" and pendencias.candidaturas == {}

    # reprovada (dado negado de volta no texto) e com outro dado sem origem: a pergunta vem antes do redator
    candidatura.confirmar(repo, pessoa, "SAP", sim=False, detalhes="", hoje=HOJE)
    (pasta / "curriculo.md").write_text(CURRICULO + "- SAP\n- Power BI\n", encoding="utf-8")
    candidatura.conferir(repo, pessoa, CODIGO, CorretorFalso(), HOJE)
    situacao, pendencias = levantar(ambiente)
    (estado,) = situacao.candidaturas
    assert (estado.conferencia, estado.a_confirmar) == ("reprovado", 1)
    assert pendencias.candidaturas == {"Power BI": (CODIGO,)}


def test_perguntas_de_requisito_e_de_candidatura(ambiente: Ambiente) -> None:  # noqa: F811
    _, pessoa, _ = ambiente
    dados = preparar(ambiente)
    pasta = pessoa.pasta / "candidaturas" / dados.pasta
    (pasta / "curriculo.md").write_text(CURRICULO + "- SAP\n", encoding="utf-8")
    conversa = Conversa("talvez", "sim", "no estágio, em 2025", "n")
    pendencias = Pendencias(
        requisitos=(Requisito("Excel avançado", 2, False),), candidaturas={"SAP": (CODIGO, "outra-vaga")}
    )
    feito = perguntar(ambiente, pendencias, conversa)
    assert (feito.requisitos, feito.candidaturas, feito.interrompido) == (1, {CODIGO, "outra-vaga"}, False)
    assert feito.total() == 2  # conta respostas, não vagas
    assert "Responda sim, não, ou só aperte Enter para pular." in conversa.avisos
    texto = respostas(pessoa)
    assert "- Excel avançado: sim. no estágio, em 2025" in texto and "- SAP: não." in texto
    assert (
        "excel avançado" in (pessoa.pasta / "entrada" / "requisitos.yml").read_text(encoding="utf-8").lower()
    )
    assert (pasta / "curriculo.md").read_text(encoding="utf-8") == CURRICULO  # o "não" tirou o item
    assert any("saiu de 1 item" in a for a in conversa.avisos)

    # Enter pula: nada é gravado
    antes = respostas(pessoa)
    feito = perguntar(ambiente, Pendencias(requisitos=(Requisito("Word", 1, True),)), Conversa(""))
    assert feito.total() == 0 and respostas(pessoa) == antes


def test_perguntas_do_setup_e_interrupcao(tmp_path: Path) -> None:
    repo = RepositorioPessoasArquivos(tmp_path)
    pessoa = repo.criar("ana-lima", "Ana Lima", date(2026, 12, 16))
    amb = (repo, pessoa, ArmazemEmMemoria())
    entrada = pessoa.pasta / "entrada"
    (entrada / "analise.md").write_text(
        "## Perguntas\n\n1. Onde você trabalhou em 2023?\n2. Usou Excel?\n", encoding="utf-8"
    )
    (entrada / "conferencia-base.md").write_text(
        "- situação: **confirmar**\n\n## Sem origem (pergunte)\n\n"
        '- "Power BI". Linha: x\n- "SAP". Linha: y\n',
        encoding="utf-8",
    )
    situacao, pendencias = guia.levantar(repo, pessoa, None, HOJE)
    assert situacao.tem_analise and situacao.base == "perguntar"
    assert pendencias.perfilador == ((1, "Onde você trabalhou em 2023?"), (2, "Usou Excel?"))
    assert pendencias.base == ("Power BI", "SAP")
    assert pendencias.linhas == {"Power BI": "x", "SAP": "y"}  # mostradas junto com a pergunta

    # a pessoa responde a primeira e para (fim da entrada): a resposta já dada fica gravada
    feito = perguntar(amb, pendencias, Conversa("Na loja X, de março a dezembro"))
    assert feito.interrompido and feito.perfilador == 1
    texto = respostas(pessoa)
    assert "setup (perguntas do perfilador)" in texto and "1. Na loja X, de março a dezembro" in texto
    assert "Onde você trabalhou" not in texto  # a pergunta não vale como origem

    # na próxima vez, só a pergunta que faltou; pular (Enter) também conta como feita
    _, pendencias = guia.levantar(repo, pessoa, None, HOJE)
    assert pendencias.perfilador == ((2, "Usou Excel?"),) and pendencias.base == ("Power BI", "SAP")
    feito = perguntar(amb, pendencias, Conversa("", "não", ""))
    assert (feito.perfilador, feito.base, feito.interrompido) == (0, 1, False)
    assert "- Power BI: não." in respostas(pessoa) and "SAP" not in respostas(pessoa)
    situacao, pendencias = guia.levantar(repo, pessoa, None, HOJE)
    assert situacao.base == "refazer" and pendencias.total() == 0

    # análise nova (perfil refeito): as perguntas novas são feitas
    (entrada / "analise.md").write_text("## Perguntas\n\n1. Qual era o seu cargo?\n", encoding="utf-8")
    assert guia.levantar(repo, pessoa, None, HOJE)[1].perfilador == ((1, "Qual era o seu cargo?"),)

    (entrada / "conferencia-base.md").write_text("- situação: **aprovado**\n", encoding="utf-8")
    assert guia.levantar(repo, pessoa, None, HOJE)[0].base == "aprovado"


def test_pendencias_do_perfil_viram_perguntas(tmp_path: Path) -> None:
    """O que o perfilador anotou como pendência no perfil é perguntado uma vez; só a resposta é gravada."""
    repo = RepositorioPessoasArquivos(tmp_path)
    pessoa = repo.criar("ana-lima", "Ana Lima", date(2026, 12, 16))
    amb = (repo, pessoa, ArmazemEmMemoria())
    (pessoa.pasta / "perfil.yml").write_text(
        "pendencias:\n  - nome exato do curso de AWS\n  - empresa de 2021\n", encoding="utf-8"
    )
    _, pendencias = guia.levantar(repo, pessoa, None, HOJE)
    assert pendencias.lacunas == ("nome exato do curso de AWS", "empresa de 2021")
    feito = perguntar(amb, pendencias, Conversa("Cloud Practitioner, concluído em 2024", ""))
    assert (feito.lacunas, feito.total(), feito.interrompido) == (1, 1, False)
    texto = respostas(pessoa)
    assert (
        "setup (pendências do currículo base)" in texto and "- Cloud Practitioner, concluído em 2024" in texto
    )
    assert "nome exato" not in texto  # a pendência não vale como origem
    assert guia.levantar(repo, pessoa, None, HOJE)[1].lacunas == ()  # pulada também conta como feita


def test_vaga_descartada_pela_pessoa_sai_das_perguntas_e_das_boas(ambiente: Ambiente) -> None:  # noqa: F811
    _, _, armazem = ambiente
    antes = filtro.notas_atuais(armazem, PERFIL, HOJE)
    (nota,) = [n for n in antes if n.incertos]
    armazem.lista = [LinhaVaga(status="Descartada pela pessoa", link=nota.vaga.link)]
    pendencias = levantar(ambiente)[1]
    assert pendencias.requisitos == ()
    assert filtro.notas_atuais(armazem, PERFIL, HOJE) == [n for n in antes if n is not nota]
    armazem.lista = [LinhaVaga(status="candidatado", link=nota.vaga.link)]  # outro status escrito à mão
    assert levantar(ambiente)[1].requisitos == (Requisito("SAP", 1, True),)
