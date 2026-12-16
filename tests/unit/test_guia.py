"""Guia do processo: próximo passo e leitura das listas de perguntas (regras puras)."""

from dataclasses import replace

import pytest
import yaml

from jobfinder.dominio.guia import (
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
    perfilador_respondido,
    perguntas_da_analise,
    proximos_passos,
)

PRONTA = Situacao(
    tem_curriculo=True,
    tem_formulario=True,
    tem_perfil=True,
    tem_analise=True,
    tem_curriculo_base=True,
    base="aprovado",
    tem_vagas=True,
)
NADA = Pendencias()
CANDIDATURA = EstadoDaCandidatura(
    codigo="gupy-1",
    tem_textos=True,
    conferencia="aprovado",
    a_confirmar=0,
    tem_docx=True,
    enviada=True,
    dias_sem_resposta=None,
)


def comandos(s: Situacao, p: Pendencias = NADA) -> list[str]:
    return [passo.comando for passo in proximos_passos(s, p)]


@pytest.mark.parametrize(
    ("mudanca", "pendencias", "comando"),
    [
        ({"tem_curriculo": False}, NADA, ""),
        ({"tem_formulario": False}, NADA, "python jf.py curriculo; python jf.py formulario"),
        ({"tem_perfil": False}, NADA, "python jf.py preferencias"),
        ({"tem_analise": False}, NADA, "/setup"),
        ({}, Pendencias(perfilador=((1, "Onde?"),)), "python jf.py perguntas"),
        ({"tem_curriculo_base": False}, NADA, "/setup"),
        ({"base": ""}, NADA, "python jf.py conferir-base"),
        ({"base": "perguntar"}, NADA, "/setup"),  # o que foi pulado sai do texto: refazer
        ({"base": "refazer"}, NADA, "/setup"),
        ({}, Pendencias(lacunas=("nome do curso de AWS",)), "python jf.py perguntas"),
    ],
)
def test_setup_um_passo_por_vez(mudanca: dict[str, object], pendencias: Pendencias, comando: str) -> None:
    # o setup vem antes de tudo e mostra só o primeiro passo que falta
    situacao = replace(PRONTA, tem_vagas=False, esperando_leitura=3, **mudanca)  # type: ignore[arg-type]
    assert comandos(situacao, pendencias) == [comando]


def test_dados_do_curriculo_base_sem_resposta() -> None:
    # pergunta primeiro, mas a pessoa pode pular e seguir: o perfilador tira o que não foi confirmado
    situacao = replace(PRONTA, base="perguntar")
    assert comandos(situacao, Pendencias(base=("SAP",))) == ["python jf.py perguntas", "/setup"]


def test_depois_do_setup() -> None:
    assert comandos(PRONTA) == []
    assert comandos(replace(PRONTA, tem_vagas=False)) == ["python jf.py buscar"]
    p = Pendencias(requisitos=(Requisito("Excel", 2, True),))
    situacao = replace(PRONTA, esperando_leitura=4, boas_sem_candidatura=2)
    passos = proximos_passos(situacao, p)
    assert [x.comando for x in passos] == ["/triar", "python jf.py perguntas", "/apply"]
    assert passos[0].quem == "ia" and "4 vaga(s)" in passos[0].texto
    assert passos[2].quem == "voce" and passos[2].texto.startswith("2 vaga(s) boa(s) (nota acima de 60)")


@pytest.mark.parametrize(
    ("mudanca", "comando"),
    [
        ({"tem_textos": False}, "/apply gupy-1"),
        ({"conferencia": ""}, "python jf.py conferir gupy-1"),
        ({"conferencia": "desatualizada"}, "python jf.py conferir gupy-1"),
        # sem Java o português não é conferido, mas o resto passou: segue para o DOCX
        ({"conferencia": "incompleto", "tem_docx": False}, "python jf.py docx gupy-1"),
        ({"conferencia": "confirmar", "a_confirmar": 2}, "python jf.py perguntas"),
        ({"conferencia": "confirmar"}, "python jf.py conferir gupy-1"),  # já respondeu: conferir de novo
        ({"conferencia": "reprovado"}, "/apply gupy-1"),
        ({"conferencia": "reprovado", "a_confirmar": 1}, "python jf.py perguntas"),  # antes do redator
        ({"tem_docx": False}, "python jf.py docx gupy-1"),
        ({"enviada": False}, "python jf.py enviada gupy-1"),
        ({"dias_sem_resposta": 9}, "python jf.py followup gupy-1"),
    ],
)
def test_passo_de_cada_candidatura(mudanca: dict[str, object], comando: str) -> None:
    c = replace(CANDIDATURA, **mudanca)  # type: ignore[arg-type]
    assert comandos(replace(PRONTA, candidaturas=(c,))) == [comando]


def test_candidatura_sem_pendencia_e_perguntas_sem_repetir() -> None:
    # 7 dias ou menos sem resposta: ainda não é hora do follow-up
    assert comandos(replace(PRONTA, candidaturas=(replace(CANDIDATURA, dias_sem_resposta=7),))) == []
    duas = (
        replace(CANDIDATURA, conferencia="confirmar", a_confirmar=1),
        replace(CANDIDATURA, codigo="gupy-2", conferencia="confirmar", a_confirmar=1),
    )
    p = Pendencias(candidaturas={"SAP": ("gupy-1", "gupy-2")})
    assert comandos(replace(PRONTA, candidaturas=duas), p) == ["python jf.py perguntas"]
    assert p.total() == 1


ANALISE = """# Análise

## Dados extraídos
1. não é pergunta

## Perguntas

1. Onde você trabalhou em 2023?
2) Usou Excel no estágio?
**3.** Qual o nome da escola?
- comentário solto

## Outra seção
4. também não
"""


def test_perguntas_da_analise() -> None:
    assert perguntas_da_analise(ANALISE) == [
        "Onde você trabalhou em 2023?",
        "Usou Excel no estágio?",
        "Qual o nome da escola?",
    ]
    assert perguntas_da_analise("# Análise\n\nSem perguntas.") == []


def test_itens_entre_aspas_e_respondidos() -> None:
    conferencia = (
        "# Conferência\n\n## Confirmar com a pessoa (dado sem origem)\n\nPergunte.\n\n"
        '- "SAP" (Ferramentas). Linha: - SAP\n- "Power BI" (Resumo). Linha: x\n\n## Avisos\n\n- "fora" (x)\n'
    )
    assert itens_entre_aspas(conferencia, "Confirmar com a pessoa") == ["SAP", "Power BI"]
    base = '## Sem origem (pergunte)\n\n- "Inglês avançado". Linha: x\n'
    assert itens_entre_aspas(base, "Sem origem") == ["Inglês avançado"]
    respostas = "## 2026-12-16, rodada\n\n- SAP: não. nunca usei\n- Excel avançado: sim.\n- texto: talvez\n"
    assert ja_respondidos(respostas) == {"sap", "excel avancado"}
    assert perfilador_respondido("## 2026-12-16, setup (perguntas do perfilador)\n\n1. sim")
    assert not perfilador_respondido(respostas)


def test_perguntas_do_perfilador_ja_feitas() -> None:
    perguntas = ["Onde?", "Quando?", "Qual empresa?"]
    todas = ((1, "Onde?"), (2, "Quando?"), (3, "Qual empresa?"))
    assert perfilador_pendentes(perguntas, PerguntasFeitas(), "") == todas
    feitas = PerguntasFeitas(assinatura_da_analise(perguntas), frozenset({1, 3}))
    assert perfilador_pendentes(perguntas, feitas, "") == ((2, "Quando?"),)
    # respondidas pelo chat (sem registro do terminal) contam como feitas
    chat = "## 2026-12-16, setup (perguntas do perfilador)\n\n1. Na loja X"
    assert perfilador_pendentes(perguntas, PerguntasFeitas(), chat) == ()
    # análise nova (perguntas diferentes): tudo de novo
    assert perfilador_pendentes([*perguntas, "Nova?"], feitas, chat)[-1] == (4, "Nova?")
    assert perfilador_pendentes([], PerguntasFeitas(), "") == ()


def test_registro_das_perguntas_feitas() -> None:
    feitas = PerguntasFeitas("abc", frozenset({2, 1}), frozenset({"power bi"}))
    assert PerguntasFeitas.de_dict(yaml.safe_load(feitas.para_texto())) == feitas
    assert PerguntasFeitas.de_dict(None) == PerguntasFeitas()
    assert PerguntasFeitas.de_dict({"perfilador": "1", "base_puladas": ["Power BI"]}) == PerguntasFeitas(
        base_puladas=frozenset({"power bi"})
    )


def test_candidatura_reprovada_depois_de_duas_rodadas_vai_para_a_pessoa() -> None:
    reprovada = replace(CANDIDATURA, conferencia="reprovado", tem_docx=False, enviada=False)
    s = replace(PRONTA, candidaturas=(replace(reprovada, reprovadas=1),))
    assert comandos(s) == ["/apply gupy-1"]
    passos = proximos_passos(replace(PRONTA, candidaturas=(replace(reprovada, reprovadas=2),)), NADA)
    assert [(p.quem, p.comando) for p in passos] == [("voce", "python jf.py conferir gupy-1")]
    assert "2 rodadas do redator" in passos[0].texto


def test_perguntas_feitas_guarda_as_lacunas() -> None:
    feitas = PerguntasFeitas(lacunas=frozenset({"nome do curso de aws"}))
    volta = PerguntasFeitas.de_dict(yaml.safe_load(feitas.para_texto()))
    assert volta.lacunas == feitas.lacunas
    assert Pendencias(lacunas=("x",), requisitos=(Requisito("y", 1, True),)).total() == 2


def test_linhas_dos_itens() -> None:
    texto = (
        '## Confirmar com a pessoa\n\n- "SAP" (currículo). Linha: Uso de SAP e Excel\n- "Trello" (mensagem)\n'
        '## Avisos\n\n- "Jira" (currículo). Linha: outra\n'
    )
    assert linhas_dos_itens(texto, "Confirmar com a pessoa") == {"SAP": "Uso de SAP e Excel"}
