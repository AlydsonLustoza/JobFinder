"""Trava contra invenção: todo dado do texto gerado precisa ter origem."""

from collections.abc import Sequence

import pytest

from jobfinder.dominio.origem import (
    Origens,
    Vocabulario,
    conferir_origem,
    montar_origens,
    palavras_da_escolaridade,
    raiz,
)

BASE = """# Ana Lima

São Paulo - SP | ana@exemplo.invalid | (11) 90000-0001

## Experiência

### Jovem aprendiz - Banco Modelo S.A. - 02/2023 a 01/2024
- Digitalização e arquivo de documentos.
- Atendimento a clientes na recepção.

## Ferramentas
- Excel (PROCV), Google Planilhas
"""
RESPOSTAS = """# Respostas da pessoa

## 2026-12-15, setup (perguntas do perfilador)

1. Fui tesoureira do grêmio em 2025, usando o Trello.

## 2026-12-16, perguntas sobre as vagas

- Rotinas de RH: não. Nunca fiz.
- Power BI: sim. Curso online em 2024.
"""
PERFIL = {
    "nome": "Ana Lima",
    "contato": {"email": "ana@exemplo.invalid", "linkedin": "https://linkedin.com/in/ana-exemplo"},
    "escolaridade": {"curso": "Administração", "instituicao": "Faculdade Exemplo", "conclusao": "2028"},
    "requisitos_que_nao_tem": ["CNH B"],
}


def origens() -> Origens:
    return montar_origens(BASE, RESPOSTAS, PERFIL)


def achados(
    texto: str,
    *,
    extras: Vocabulario | None = None,
    secoes_com_extras: Sequence[str] = (),
    incertos: Sequence[str] = (),
) -> list[tuple[str, str]]:
    r = conferir_origem(
        texto, "currículo", origens(), extras=extras, secoes_com_extras=secoes_com_extras, incertos=incertos
    )
    return [(a.tipo, a.item) for a in r.achados]


@pytest.mark.parametrize(
    ("a", "b"),
    [("organizei", "organização"), ("Lancei", "lançamento"), ("apoiei", "apoio"), ("planilhas", "planilha")],
)
def test_raiz_junta_variacoes(a: str, b: str) -> None:
    assert raiz(a) == raiz(b)


def test_texto_fiel_ao_curriculo_passa() -> None:
    texto = """# Ana Lima
São Paulo - SP | ana@exemplo.invalid | (11) 90000-0001
## Experiência
### Jovem aprendiz - Banco Modelo S.A. - 02/2023 a 01/2024
- Digitalizei e arquivei documentos; atendi clientes na recepção.
- Uso de Excel com PROCV.
## Formação
- **Administração** - Faculdade Exemplo - conclusão prevista em 2028
"""
    assert achados(texto) == []


def test_dado_sem_origem_vira_confirmar() -> None:
    texto = "### Analista - Transportes Rápidos - 2019 a 2021\n- Uso de SAP. Contato: outra@exemplo.invalid"
    itens = achados(texto)
    assert ("confirmar", "2019") in itens and ("confirmar", "2021") in itens
    assert ("confirmar", "Transportes Rápidos") in itens and ("confirmar", "SAP") in itens
    assert ("confirmar", "outra@exemplo.invalid") in itens
    assert all(tipo == "confirmar" for tipo, _ in itens)
    # o mesmo dado aparece uma vez só, mesmo repetido no texto
    assert len(achados("SAP e SAP de novo")) == 1


def test_sigla_curta_so_vale_igual() -> None:
    assert achados("- RH") == [("confirmar", "RH")]
    assert achados("- PROCV") == []


def test_dado_so_nas_respostas_e_aceito_com_aviso() -> None:
    r = conferir_origem("- Tesoureira do grêmio (Trello), 2025", "currículo", origens())
    tipos = {(a.tipo, a.item, a.rodada) for a in r.achados}
    assert ("so_respostas", "Trello", "2026-12-15, setup (perguntas do perfilador)") in tipos
    assert ("so_respostas", "2025", "2026-12-15, setup (perguntas do perfilador)") in tipos
    assert r.do_tipo("confirmar") == []


def test_resposta_nao_e_requisito_que_nao_tem_viram_negados() -> None:
    o = origens()
    assert o.negados == ("CNH B", "Rotinas de RH")
    itens = achados("- Experiência com rotinas de RH e CNH B.\n- Power BI (curso, 2024)")
    assert ("negado", "Rotinas de RH") in itens and ("negado", "CNH B") in itens
    assert ("so_respostas", "Power BI") in itens  # "Power BI: sim" vale como origem
    assert ("confirmar", "RH") not in itens  # já reprova dentro de "rotinas de RH"
    assert ("confirmar", "CNH") not in itens


def test_requisito_incerto_no_texto_vira_pergunta() -> None:
    itens = achados("- experiência com recrutamento e seleção", incertos=["Recrutamento e seleção"])
    assert itens == [("confirmar", "Recrutamento e seleção")]


def test_dados_da_vaga_so_valem_nas_secoes_indicadas() -> None:
    extras = Vocabulario.de_texto("Empresa Nova Estágio em Logística")
    texto = "## Objetivo\nEstágio em Logística na Empresa Nova\n## Experiência\n- Logística"
    itens = achados(texto, extras=extras, secoes_com_extras=["Objetivo"])
    assert itens == [("confirmar", "Logística")]
    assert achados(texto, extras=extras) == []  # sem seções indicadas: vale no texto todo


def test_site_e_numeros_do_formulario_valem() -> None:
    assert achados("LinkedIn: https://linkedin.com/in/ana-exemplo | conclusão em 2028") == []
    assert achados("site: www.outro.com.br") == [("confirmar", "www.outro.com.br")]


def test_comentarios_e_palavras_comuns_sao_ignorados() -> None:
    texto = "<!-- rascunho 2030 -->\n## Experiência Profissional\nAtenciosamente,\nPrezados"
    assert achados(texto) == []


@pytest.mark.parametrize(
    "linha",
    [
        "Assumiu a função por iniciativa própria.",
        "Essas experiências me ajudaram a crescer.",
        "Organizei a planilha. Atendia clientes na recepção.",
        "Ofereceu-se para cuidar da planilha.",
        # rótulos de currículo e verbos curtos (teste com pessoa fictícia, 2026-12-16)
        "Nome: Planilha",
        "Linguagens: Planilha. Frameworks e bibliotecas: Planilha.",
        "Versionamento: Planilha. Ambiente: Planilha. Métodos de trabalho: Planilha.",
        "Fez a planilha. Código na planilha.",
        "Tem a planilha. Usou a planilha. Organizou a planilha.",
    ],
)
def test_palavra_comum_no_inicio_da_frase_nao_e_dado(linha: str) -> None:
    origens = montar_origens("Planilha, recepção, clientes, iniciativa, função, experiências.", "", {})
    assert conferir_origem(linha, "currículo", origens).achados == []


@pytest.mark.parametrize(
    ("linha", "dado"), [("Protheus no dia a dia.", "Protheus"), ("Fui à Agência Viajou.", "Agência Viajou")]
)
def test_nome_no_inicio_da_frase_continua_conferido(linha: str, dado: str) -> None:
    achados = conferir_origem(linha, "currículo", montar_origens("dia", "", {}))
    assert [a.item for a in achados.achados] == [dado]


def test_sim_mais_novo_desfaz_o_nao() -> None:
    respostas = (
        "## 2026-12-16, perguntas sobre as vagas\n\n- Empatia: não. sem exemplo\n\n"
        "## 2026-12-16, perguntas sobre as vagas\n\n- Empatia: sim. soft skill: não precisa de prova\n"
    )
    o = montar_origens(BASE, respostas, PERFIL)
    assert "Empatia" not in o.negados
    assert "Empatia" in montar_origens(BASE, respostas.split("\n\n## ", maxsplit=1)[0], PERFIL).negados


def test_juntar_vocabularios() -> None:
    junto = Vocabulario.de_texto("Excel 2024").juntar(Vocabulario.de_texto("Empatia ana@x.invalid"))
    assert junto.tem_palavra("Empatia") and junto.tem_palavra("Excel")
    assert "2024" in junto.numeros and "ana@x.invalid" in junto.enderecos


def test_preferencias_do_formulario_valem_como_origem() -> None:
    """Cidades e contratos marcados no formulário podem aparecer no objetivo do currículo."""
    perfil = {
        "preferencias": {
            "cidades_aceitas": ["Recife", "Olinda"],
            "tipos_contrato": ["CLT", "PJ"],
            "modalidades_aceitas": ["remoto", "presencial"],
        }
    }
    texto = (
        "# Ana\n## Objetivo\nTrabalho remoto ou presencial em Recife ou Olinda.\nAceita contrato CLT ou PJ.\n"
    )
    assert conferir_origem(texto, "currículo", montar_origens("# Ana\n", "", perfil)).achados == []
    assert [
        a.item for a in conferir_origem(texto, "currículo", montar_origens("# Ana\n", "", {})).achados
    ] == [
        "Recife",
        "Olinda",
        "CLT",
        "PJ",
    ]


def test_escolaridade_do_perfil_comprova_graduacao_e_engenheiro() -> None:
    """Quem tem Engenharia da Computação completa é formado, tem graduação e é engenheiro."""
    perfil = {"escolaridade": {"nivel": "superior", "curso": "Engenharia da Computação"}}
    origens = montar_origens("# Caio\n", "", perfil)
    texto = "# Caio\n## Resumo\nEngenheiro da Computação formado, com graduação concluída.\n"
    assert conferir_origem(texto, "currículo", origens).achados == []
    assert "engenheiro" not in palavras_da_escolaridade({"nivel": "superior_cursando", "curso": "Engenharia"})
    assert "graduacao" not in palavras_da_escolaridade({"nivel": "medio"})
    assert "pós-graduação" in palavras_da_escolaridade({"nivel": "pos", "curso": "Direito"})
    assert palavras_da_escolaridade(None) == ""


def test_verbos_comuns_da_mensagem_nao_sao_dados() -> None:
    origens = montar_origens("# Ana\n\nAtendente.", "", {})
    texto = (
        "Acredito que posso contribuir. Trago experiência em atendimento. Atuo com arquivo. "
        "Envio meu currículo. Emito notas fiscais. **Comportamentais**: proatividade."
    )
    assert conferir_origem(texto, "mensagem", origens).achados == []
