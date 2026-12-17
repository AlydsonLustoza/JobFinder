"""Candidatura (vaga.md, vaga.json, palavras-chave) e a conferência dos textos do redator."""

import json
from dataclasses import replace

import pytest

from jobfinder.dominio.candidatura import (
    DadosDaCandidatura,
    RequisitoDaVaga,
    cargo_curto,
    empresa_tem_nome,
    ler_dados,
    montar_dados,
    nome_da_empresa,
    nome_da_pasta,
    palavras_chave,
    texto_da_vaga,
)
from jobfinder.dominio.conferencia import (
    ProblemaPortugues,
    aplicar_correcoes,
    assinatura,
    conferir_textos,
    contar_reprovadas,
    correcoes_seguras,
    dados_conferidos,
    filtrar_portugues,
    ler_conferencia,
    ler_reprovadas,
    texto_da_conferencia,
    tirar_dado_negado,
)
from jobfinder.dominio.erros import EntradaInvalida
from jobfinder.dominio.nota import FIM_DO_TEXTO, Nota, ler_avaliacao, saberes_de
from jobfinder.dominio.origem import Origens, Vocabulario, montar_origens
from tests.unit.test_nota import PERFIL, VAGA, dados_ia


@pytest.mark.parametrize(
    ("titulo", "curto"),
    [
        ("Estágio em RH | Recrutamento e Seleção", "Estágio em RH"),
        ("Estágio em Comércio Exterior, Administração - MSL (SANTOS/SP)", "Estágio em Comércio Exterior"),
        ("Estagiária (o) Superior - Recursos Humanos", "Estagiária Superior"),
        ("Auxiliar Administrativo", "Auxiliar Administrativo"),
        ("(SP)", "(SP)"),
    ],
)
def test_cargo_curto(titulo: str, curto: str) -> None:
    assert cargo_curto(titulo) == curto


def test_empresa_e_pasta() -> None:
    assert not empresa_tem_nome(" Confidencial ") and empresa_tem_nome("Empresa Boa")
    assert nome_da_pasta(VAGA, "gupy-abc") == "empresa-boa-estagio-administrativo-gupy-abc"
    assert nome_da_pasta(replace(VAGA, empresa="", titulo="!!!"), "gupy-abc") == "gupy-abc"


def test_palavras_chave() -> None:
    reqs = [
        RequisitoDaVaga("Word", False, "tem"),
        RequisitoDaVaga("SAP", True, "incerto"),
        RequisitoDaVaga("Excel", True, "tem"),
    ]
    assert palavras_chave(reqs) == ("Excel", ("Word",))
    assert palavras_chave(reqs[:1]) == ("Word", ())
    assert palavras_chave(reqs[1:2]) == ("", ())


def test_curso_pedido_nao_e_palavra_chave() -> None:
    """A Formação (montada pelo script) já mostra o curso: copiar a frase da vaga citaria cursos que a
    pessoa não fez ("Ciências da Computação" para quem fez Engenharia da Computação)."""
    curso = "Graduação em Ciências da Computação, Engenharia da Computação ou afins"
    reqs = [RequisitoDaVaga(curso, True, "tem"), RequisitoDaVaga("Python", True, "tem")]
    assert palavras_chave(reqs) == ("Python", ())
    d = replace(dados(), requisitos=tuple(reqs))
    assert f"- {curso} (obrigatório): a pessoa tem (curso: já aparece na Formação" in texto_da_vaga(d)


def dados(**mudancas: object) -> DadosDaCandidatura:
    ia = ler_avaliacao(
        dados_ia(
            requisitos=[
                {"nome": "Excel intermediário", "obrigatorio": True, "situacao": "tem"},
                {"nome": "Word", "obrigatorio": False, "situacao": "tem"},
                {"nome": "SAP", "obrigatorio": False, "situacao": "incerto"},
                {"nome": "rotinas de RH", "obrigatorio": False, "situacao": "incerto"},
            ]
        ),
        "t.json",
    )
    nota = Nota(VAGA, None, 94, alertas=("confira o local",))
    base = montar_dados("gupy-abc", nota, ia, saberes_de(PERFIL, {}), "2026-12-15")
    return replace(base, **mudancas)  # type: ignore[arg-type]


def test_dados_e_vaga_md() -> None:
    d = dados()
    assert d.palavra_principal == "Excel intermediário" and d.outras_palavras == ("Word",)
    assert d.incertos == ("SAP",) and d.nao_tem == ("rotinas de RH",)  # o perfil diz que não tem
    texto = texto_da_vaga(d)
    assert "**cargo para citar na mensagem:** Estágio administrativo" in texto
    assert "o nível é o da pessoa):** Excel intermediário" in texto
    assert "- rotinas de RH (desejável): a pessoa NÃO tem" in texto
    assert "## Alertas" in texto and texto.rstrip().endswith(FIM_DO_TEXTO)
    sem_nada = texto_da_vaga(replace(d, palavra_principal="", requisitos=(), alertas=()))
    assert "- nenhuma:" in sem_nada and "## Requisitos" not in sem_nada
    assert "(sem nome real)" in texto_da_vaga(replace(d, vaga=replace(VAGA, empresa="Confidencial")))


def test_vaga_json_ida_e_volta() -> None:
    d = dados()
    assert ler_dados(json.loads(json.dumps(d.para_dict())), "vaga.json") == d
    with pytest.raises(EntradaInvalida, match="formato errado"):
        ler_dados([], "vaga.json")
    ruim = d.para_dict()
    ruim["requisitos"] = [{"nome": "X", "obrigatorio": True, "situacao": "talvez"}]
    with pytest.raises(EntradaInvalida, match="situação desconhecida"):
        ler_dados(ruim, "vaga.json")
    ruim["requisitos"] = []
    del ruim["cargo_curto"]
    with pytest.raises(EntradaInvalida, match="cargo_curto"):
        ler_dados(ruim, "vaga.json")


# ---- conferência ----------------------------------------------------------------------------------------

BASE = (
    "# Ana Lima\n\nana@exemplo.invalid\n\n"
    "## Ferramentas\n- Excel intermediário, Word\n- Estágio na Loja Azul em 2024\n"
)
CURRICULO = """# Ana Lima

ana@exemplo.invalid

## Objetivo

Estágio administrativo na Empresa Boa.

## Ferramentas

- Excel intermediário, Word
- Estágio na Loja Azul em 2024
"""
MENSAGEM = (
    "Assunto: Candidatura para Estágio administrativo\n\n"
    "Olá, equipe da Empresa Boa! Uso Excel intermediário.\n\nAna Lima"
)


def origens() -> Origens:
    return montar_origens(BASE, "", PERFIL)


def test_texto_bom_e_aprovado() -> None:
    c = conferir_textos(dados(), CURRICULO, MENSAGEM, origens(), portugues=[])
    assert c.reprovacoes == [] and c.situacao == "aprovado"
    texto = texto_da_conferencia(c, "2026-12-15")
    assert "- situação: **aprovado**" in texto
    assert ler_conferencia(texto) == ("aprovado", assinatura(CURRICULO, MENSAGEM, dados_conferidos(dados())))
    # outro nome de empresa (vaga preparada de novo): a conferência não vale mais
    outra = replace(dados(), vaga=replace(dados().vaga, empresa="Outra"))
    assert assinatura(CURRICULO, MENSAGEM, dados_conferidos(outra)) != ler_conferencia(texto)[1]
    assert ler_conferencia("nada") == ("", "")


def test_reprovacoes() -> None:
    longo = CURRICULO.replace("# Ana Lima", "Ana Lima") + "\n".join(
        f"- linha {i} " + "texto " * 40 for i in range(60)
    )
    longo = longo.replace("Excel intermediário", "Planilhas") + "\n- Experiência com rotinas de RH"
    problema = ProblemaPortugues("CONCORDANCIA", "GRAMMAR", "Concordância.", "as coisa", ("as coisas",))
    c = conferir_textos(dados(), longo, "Olá! Ana", origens(), portugues=[problema])
    texto = "\n".join(c.reprovacoes)
    assert "a pessoa disse que não tem" in texto  # rotinas de RH
    assert "começar com o nome" in texto
    assert "não cita a empresa" in texto and "não cita o cargo" in texto
    assert 'falta a palavra-chave principal da vaga no currículo: "Excel intermediário"' in texto
    assert "Sugestão: as coisas." in texto
    assert c.situacao == "reprovado"
    assert "## O que precisa mudar" in texto_da_conferencia(c, "2026-12-15")


def test_confirmar_avisos_e_incompleto() -> None:
    curriculo = CURRICULO + "- SAP e Trello\n" + "- texto " * 1 + "\n"
    respostas = "## 2026-12-16, confirmação\n\n- Trello: sim. Usei no grêmio."
    o = montar_origens(BASE, respostas, PERFIL)
    d = dados(vaga=replace(VAGA, empresa="Confidencial"), outras_palavras=("Word", "PowerPoint"))
    mensagem = "Assunto: Candidatura para Estágio administrativo\n\n" + "palavra " * 210
    c = conferir_textos(d, curriculo, mensagem, o, portugues=None, portugues_erro="sem Java")
    assert c.empresa_na_mensagem is None
    assert [a.item for a in c.do_tipo("confirmar")] == ["SAP"]  # SAP também é requisito incerto da vaga
    assert c.situacao == "confirmar"
    texto = texto_da_conferencia(c, "2026-12-15")
    assert '- "SAP" (currículo)' in texto and "python jf.py confirmar" in texto
    assert "veio das respostas (2026-12-16, confirmação)" in texto
    assert "não aparecem: PowerPoint" in texto
    assert "confira quem contrata" in texto and "210 palavras" not in texto  # conta todas as palavras
    assert "a correção de português não rodou: sem Java" in texto
    # sem nada para confirmar, falta só o português
    c2 = conferir_textos(dados(), CURRICULO, MENSAGEM, origens(), portugues=None, portugues_erro="sem Java")
    assert c2.situacao == "incompleto"


def test_palavra_chave_aceita_o_nivel_da_pessoa() -> None:
    d = dados(palavra_principal="Excel básico", outras_palavras=("Noções de Word", "Pacote Office"))
    c = conferir_textos(d, CURRICULO, MENSAGEM, origens(), portugues=[])
    assert c.tem_principal and c.faltam_outras == ("Pacote Office",)
    c = conferir_textos(
        replace(d, palavra_principal="Básico em"), CURRICULO, MENSAGEM, origens(), portugues=[]
    )
    assert not c.tem_principal


def test_sugestao_de_estilo_so_avisa() -> None:
    estilo = ProblemaPortugues("REPETICAO", "STYLE", "Palavra repetida.", "muito muito", onde="mensagem")
    c = conferir_textos(dados(), CURRICULO, MENSAGEM, origens(), portugues=[estilo])
    assert c.situacao == "aprovado" and c.sugestoes == [estilo]
    texto = texto_da_conferencia(c, "2026-12-15")
    assert 'sugestão de estilo (mensagem): Palavra repetida. Trecho: "muito muito"' in texto


def test_filtrar_portugues() -> None:
    vocabulario = Vocabulario.de_texto("PROCV Grêmio Universitaria")
    problemas = [
        ProblemaPortugues("MORFOLOGIK_RULE_PT_BR", "TYPOS", "Ortografia.", "PROCV"),
        ProblemaPortugues("MORFOLOGIK_RULE_PT_BR", "TYPOS", "Ortografia.", "Universitaria"),
        ProblemaPortugues("MORFOLOGIK_RULE_PT_BR", "TYPOS", "Ortografia.", "exelente"),
        ProblemaPortugues("WHITESPACE_RULE", "TYPOGRAPHY", "Espaço.", "  "),
        ProblemaPortugues("SEPARADORES_DE_ESTADOS_BRASILEIROS_X", "TYPOGRAPHY", "Meia-risca.", " - SP"),
        ProblemaPortugues("CONCORDANCIA", "GRAMMAR", "Concordância.", "as coisa"),
    ]
    assert [p.trecho for p in filtrar_portugues(problemas, [vocabulario])] == ["exelente", "as coisa"]
    # trecho escrito assim pela própria pessoa (currículo base ou respostas) não reprova
    da_pessoa = [
        ProblemaPortugues("CONCORDANCIA", "GRAMMAR", "Concordância.", "das sprints"),
        ProblemaPortugues("CONCORDANCIA", "GRAMMAR", "Concordância.", "as coisa"),
    ]
    origem = "Organizava as tarefas das sprints no Jira."
    assert [p.trecho for p in filtrar_portugues(da_pessoa, [], origem)] == ["as coisa"]


def test_conferir_usa_as_respostas_contra_falso_erro_de_portugues() -> None:
    problema = ProblemaPortugues("CONCORDANCIA", "GRAMMAR", "Concordância.", "das sprints")
    sem = conferir_textos(dados(), CURRICULO, MENSAGEM, origens(), portugues=[problema])
    com = conferir_textos(
        dados(),
        CURRICULO,
        MENSAGEM,
        origens(),
        portugues=[problema],
        respostas="- Jira: sim. Tarefas das sprints.",
    )
    assert sem.situacao == "reprovado" and com.situacao == "aprovado"


def test_contar_reprovadas() -> None:
    problema = ProblemaPortugues("CONCORDANCIA", "GRAMMAR", "Concordância.", "as coisa")
    ruim = conferir_textos(dados(), CURRICULO, MENSAGEM, origens(), portugues=[problema])
    boa = conferir_textos(dados(), CURRICULO, MENSAGEM, origens(), portugues=[])
    outra = conferir_textos(dados(), CURRICULO + "- Word\n", MENSAGEM, origens(), portugues=[problema])
    assert contar_reprovadas(None, ruim) == 1 and contar_reprovadas(None, boa) == 0
    ruim.reprovadas = 1
    primeira = texto_da_conferencia(ruim, "2026-12-16")
    assert ler_reprovadas(primeira) == 1 and ler_reprovadas("nada") == 0
    assert contar_reprovadas(primeira, ruim) == 1  # o mesmo texto conferido de novo não é outra rodada
    assert contar_reprovadas(primeira, outra) == 2  # texto novo (rodada do redator), reprovado de novo
    assert contar_reprovadas(primeira, boa) == 1  # aprovado: guarda a contagem
    antiga = primeira.replace("<!-- reprovadas: 1 -->", "")  # conferência gravada antes da contagem
    assert contar_reprovadas(antiga, ruim) == 1


@pytest.mark.parametrize(
    ("titulo", "curto"),
    [
        ("ATENDENTE | RECIFE/PE", "Atendente"),
        ("AUXILIAR DE RH - SÃO PAULO", "Auxiliar de RH"),
        ("ATENDENTE DE RESTAURANTE ( TORRE - RECIFE/PE)", "Atendente de restaurante"),
        ("Analista de TI", "Analista de TI"),
    ],
)
def test_cargo_em_caixa_alta(titulo: str, curto: str) -> None:
    assert cargo_curto(titulo) == curto


def test_soft_skill_da_vaga_entra_no_texto_sem_outra_origem() -> None:
    ia = ler_avaliacao(
        dados_ia(
            requisitos=[
                {"nome": "Excel intermediário", "obrigatorio": True, "situacao": "tem"},
                {"nome": "Proatividade", "obrigatorio": True, "situacao": "incerto"},
                {"nome": "Garra", "obrigatorio": False, "situacao": "incerto", "comportamento": True},
            ]
        ),
        "x.json",
    )
    d = montar_dados("gupy-abc", Nota(VAGA, None, 94), ia, saberes_de(PERFIL, {}), "2026-12-16")
    assert d.comportamentos == ("Proatividade", "Garra") and d.incertos == ()
    assert "- Proatividade (obrigatório): a pessoa tem (soft skill: não precisa de comprovação)" in (
        texto_da_vaga(d)
    )
    assert ler_dados(json.loads(json.dumps(d.para_dict())), "vaga.json") == d
    curriculo = CURRICULO + "- Proatividade e Garra\n"
    c = conferir_textos(d, curriculo, MENSAGEM, origens(), portugues=[])
    assert c.do_tipo("confirmar") == [] and c.situacao == "aprovado"


# ---- correções feitas pelo script, sem o redator ------------------------------------------------------


def _typo(trecho: str, *sugestoes: str, categoria: str = "TYPOS") -> ProblemaPortugues:
    return ProblemaPortugues("R", categoria, "Erro.", trecho, sugestoes)


def test_correcoes_seguras_so_acento_e_maiuscula() -> None:
    problemas = [
        _typo("experiencia", "experiência"),
        _typo("brasil", "Brasil"),
        _typo("atendimeto", "atendimento"),  # muda letra: fica para o redator
        _typo("tecnico", "técnico", "técnica"),  # duas sugestões
        _typo("Excel avancado", "Excel avançado"),  # mais de uma palavra
        _typo("voce", "você", categoria="GRAMMAR"),
    ]
    assert correcoes_seguras(problemas) == {"experiencia": "experiência", "brasil": "Brasil"}


def test_aplicar_correcoes_troca_palavra_inteira() -> None:
    texto = "## Resumo\n\nexperiencia e experienciação; experiencia."
    assert aplicar_correcoes(texto, {"experiencia": "experiência"}) == (
        "## Resumo\n\nexperiência e experienciação; experiência."
    )


@pytest.mark.parametrize(
    ("curriculo", "dado", "esperado", "tirados"),
    [
        ("- SAP\n- Word", "SAP", "- Word", 1),
        ("- Excel intermediário, SAP; Word", "sap", "- Excel intermediário, Word", 1),
        ("- **SAP**", "SAP", "", 1),
        (
            "- Usei SAP todos os dias no controle de estoque",
            "SAP",
            "- Usei SAP todos os dias no controle de estoque",
            0,
        ),
        ("Resumo com SAP.", "SAP", "Resumo com SAP.", 0),
        ("- Excel intermediário", "Excel avançado", "- Excel intermediário", 0),
        ("- Excel avançado, Word", "Excel intermediário", "- Word", 1),
        ("- Excel básico", "Excel", "", 1),
    ],
)
def test_tirar_dado_negado(curriculo: str, dado: str, esperado: str, tirados: int) -> None:
    assert tirar_dado_negado(curriculo, dado) == (esperado, tirados)


@pytest.mark.parametrize(
    ("pagina", "titulo", "empresa"),
    [
        ("Cresol Oficial", "Analista de Sistemas | Cresol Confederação ", "Cresol Confederação"),
        ("Cresol Oficial", "Analista de Testes (Sistemas 4) | Cresol CSC (remoto)", "Cresol CSC"),
        ("Cresol Oficial", "Analista de Sistemas", "Cresol"),
        ("Carreiras Natura", "Vendedora", "Natura"),
        ("Unifique Telecomunicações", "Analista de Sistemas", "Unifique Telecomunicações"),
        ("Oficial", "", "Oficial"),  # nunca fica sem nome
        ("", "", ""),
    ],
)
def test_nome_da_empresa(pagina: str, titulo: str, empresa: str) -> None:
    """Nome da página de vagas (Gupy) sem "Oficial", "Carreiras"...; o título pode ter o nome completo."""
    assert nome_da_empresa(pagina, titulo) == empresa


def test_nome_da_vaga_como_publicado_nao_e_erro_de_portugues() -> None:
    agencia = ProblemaPortugues("CRASE", "GRAMMAR", "Acento.", "AGENCIA", ("AGÊNCIA",))
    estagio = ProblemaPortugues("VERBO", "GRAMMAR", "Acento.", "para Estagio", ("para Estágio",))
    outro = ProblemaPortugues("VERBO", "GRAMMAR", "Acento.", "a agencia", ("a agência",))
    nomes = "LH AGENCIA DE VIAGENS\nEstagio de configuração"
    assert filtrar_portugues([agencia, estagio, outro], [], "", nomes) == [outro]
    assert filtrar_portugues([agencia], [], "", "") == [agencia]
