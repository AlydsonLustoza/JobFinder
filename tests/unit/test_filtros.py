from dataclasses import replace
from datetime import date

import pytest

from jobfinder.dominio.erros import EntradaInvalida
from jobfinder.dominio.filtros import (
    Avaliacao,
    Recorte,
    avaliar,
    cidades_no_texto,
    criterios_de,
    juntar_recortes,
    recortes_da_busca,
    republicadas,
    salario_informado,
    separar_repetidas,
)
from jobfinder.dominio.lista_vagas import LinhaVaga, linhas_descartadas, montar_lista
from jobfinder.dominio.vaga import DetalheVaga, Vaga, acumular, completar, conferir_link

HOJE = date(2026, 12, 15)
PERFIL = {
    "localizacao": {"cidade": "Recife", "estado": "PE"},
    "preferencias": {
        "regimes_aceitos": ["CLT", "estagio"],
        "modalidades_aceitas": ["remoto", "presencial"],
        "cidades_aceitas": ["Recife", "Jaboatão dos Guararapes"],
    },
    "cargos_descartados": ["vendedor externo"],
    "palavras_eliminatorias": ["comissão", "porta a porta"],
    "salario_minimo": 1800,
}
CRITERIOS = criterios_de(PERFIL)
BOA = Vaga(
    id="gupy:1",
    fonte="gupy",
    titulo="Atendente",
    empresa="Loja Boa",
    link="https://loja.gupy.io/jobs/1",
    pagina_busca="p",
    cidade="Recife",
    estado="PE",
    modalidade="presencial",
    contrato="CLT",
    publicada_em="2026-12-10",
    prazo="2027-01-10",
    descricao="Atendimento ao cliente. Salário: R$ 2.000,00 e vale-transporte.",
    coletada_em="2026-12-15T09:00:00",
)


def julgar(**mudancas: object) -> Avaliacao:
    return avaliar(replace(BOA, **mudancas), CRITERIOS, HOJE)  # type: ignore[arg-type]


def test_vaga_boa_passa() -> None:
    av = julgar()
    assert av.situacao == "candidata"
    assert av.descarte == () and av.alertas == ()


@pytest.mark.parametrize(
    ("mudancas", "motivo"),
    [
        ({"prazo": "2026-12-14"}, "inscrições encerradas em 2026-12-14"),
        ({"publicada_em": "2026-11-01"}, "publicada há mais de 30 dias"),
        ({"titulo": "Vendedor Externo"}, "cargo que a pessoa não quer: 'vendedor externo'"),
        ({"descricao": "Salário fixo + COMISSÃO"}, "palavra eliminatória 'comissao'"),
        ({"descricao": "Vendas porta-a-porta"}, None),  # hífen: não é a mesma expressão
        ({"descricao": "Pague a taxa de inscrição de R$ 50"}, "sinal de golpe: 'taxa de inscricao'"),
        ({"descricao": "Salário de R$ 1.200,00 a R$ 1.500,00"}, "salário informado (R$ 1.500,00) abaixo"),
        ({"salario": "R$ 1.300,00", "descricao": ""}, "abaixo do mínimo (R$ 1.800,00)"),
        ({"contrato": "PJ"}, "contrato PJ fora dos aceitos (CLT, estagio)"),
        ({"contrato": "cooperado"}, "contrato autonomo fora dos aceitos"),
        ({"descricao": "Remuneração somente comissão."}, "contrato autonomo fora dos aceitos"),
        ({"modalidade": "hibrido"}, "modalidade hibrido fora das aceitas"),
        ({"empresa": "Confidencial"}, "empresa confidencial ('Confidencial')"),
        ({"empresa": "Empresa sigilosa"}, "empresa confidencial"),
        ({"empresa": "vagasconfidenciaise"}, "empresa confidencial ('vagasconfidenciaise')"),
        ({"titulo": "Atendente | Vagas Confidenciais"}, "vaga confidencial (no título)"),
        ({"titulo": "Atendente - Vaga Confidencial"}, "vaga confidencial (no título)"),
        (
            {"link": "https://vagasconfidenciais.gupy.io/jobs/1"},
            "empresa confidencial (no endereço da vaga: vagasconfidenciais)",
        ),
        (
            {"cidade": "São Paulo", "estado": "SP"},
            "vaga presencial em São Paulo-SP, fora das cidades aceitas",
        ),
    ],
)
def test_descartes(mudancas: dict[str, object], motivo: str | None) -> None:
    av = julgar(**mudancas)
    if motivo is None:
        assert av.situacao == "candidata"
    else:
        assert av.situacao == "descartada"
        assert any(motivo in m for m in av.descarte), av.descarte


@pytest.mark.parametrize(
    ("mudancas", "alerta"),
    [
        ({"descricao": ""}, "sem descrição"),
        ({"cidade": ""}, "vaga presencial sem cidade informada"),
        ({"modalidade": ""}, "modalidade não informada"),
        ({"titulo": "Atendente remoto"}, "o campo diz presencial, mas o texto fala em remoto"),
        ({"empresa": "Não informada"}, "empresa não identificada ('Não informada')"),
        ({"empresa": ""}, "empresa não informada"),
        (
            {"descricao": "Modelo de trabalho: Híbrido. Salário a combinar."},
            "o campo diz presencial, mas o texto fala em hibrido",
        ),
        ({"titulo": "Atendente (SANTOS/SP)"}, "o campo diz Recife-PE, mas o texto fala em Santos-SP"),
        (
            {"cidade": "", "titulo": "Atendente | Campos do Jordão - SP"},
            "o texto diz que a vaga é em Campos do Jordao-SP, fora das cidades aceitas",
        ),
        (
            {"cidade": "", "descricao": "Local: Av. Brasil - Rio de Janeiro/RJ e Niterói/RJ"},
            "Rio de Janeiro-RJ, Niteroi-RJ",
        ),
        ({"titulo": "Atendente - PcD"}, "PcD"),
        ({"contrato": "banco_de_talentos"}, "banco de talentos"),
        ({"contrato": "trainee"}, "trainee"),
        ({"contrato": "freela"}, "tipo de contrato não reconhecido: 'freela'"),
        ({"descricao": "Envie seus dados bancários"}, "sinal suspeito: 'dados bancarios'"),
        ({"descricao": "Para começar, é preciso comprar o kit de vendas"}, "sinal suspeito: 'comprar o kit'"),
    ],
)
def test_alertas(mudancas: dict[str, object], alerta: str) -> None:
    av = julgar(**mudancas)
    assert av.situacao == "verificar"
    assert any(alerta in a for a in av.alertas), av.alertas


def test_beneficio_de_kit_escolar_nao_e_golpe() -> None:
    assert julgar(descricao="Damos aquela ajuda na compra do kit escolar dos filhos.").situacao == "candidata"


def test_jaboatao_com_e_sem_acento_e_mesma_cidade() -> None:
    assert julgar(cidade="Jaboatao dos Guararapes").situacao == "candidata"


@pytest.mark.parametrize(
    ("mudancas", "situacao"),
    [
        # cidade com a UF errada: mesmo nome, outro estado
        ({"cidade": "Recife", "estado": "BA"}, "descartada"),
        ({"cidade": "Recife", "estado": "Pernambuco"}, "candidata"),
        ({"cidade": "Recife", "estado": ""}, "candidata"),
        # campo fora das cidades, mas o texto diz uma cidade aceita: ambígua, vai para conferir
        (
            {"cidade": "São Paulo", "estado": "SP", "descricao": "Local de trabalho: Boa Viagem - Recife/PE"},
            "verificar",
        ),
        # campo e texto fora das cidades aceitas
        ({"cidade": "São Paulo", "estado": "SP", "descricao": "Trabalho em Santos/SP"}, "descartada"),
        # o texto diz que é remota e a pessoa aceita remoto: a cidade não importa, mas confere
        ({"cidade": "São Paulo", "estado": "SP", "descricao": "Vaga 100% remota."}, "verificar"),
        # o texto diz híbrido e o campo presencial; a pessoa não aceita híbrido, mas aceita presencial
        ({"descricao": "Modelo de trabalho: híbrido"}, "verificar"),
        # o texto fala de suporte remoto (não é modalidade): nada muda
        ({"descricao": "Dar suporte remoto aos clientes."}, "candidata"),
        # palavras que não são cidade antes da barra são ignoradas
        ({"descricao": "Escala 6x1 e/ou 12/36, trabalho em Recife/PE."}, "candidata"),
    ],
)
def test_cidade_uf_e_modalidade_no_texto(mudancas: dict[str, object], situacao: str) -> None:
    av = julgar(**mudancas)
    assert av.situacao == situacao, (av.descarte, av.alertas)


@pytest.mark.parametrize(
    ("titulo", "descricao", "esperado"),
    [
        ("Assistente - Agência de Nazaré Paulista/SP", "", [("nazare paulista", "SP")]),
        ("Atendente | Ag. de Mercedes - PR", "", [("mercedes", "PR")]),
        ("Atendente", "Cooperativa Sicredi Fronteiras PR/SC", []),
        (
            "Atendente",
            "Trabalho em uma empresa grande de tecnologia e inovação em Recife/PE",
            [("recife", "PE")],
        ),
        ("Atendente", "Escritório na região de muitas empresas grandes do centro/SP", []),
        ("Atendente", "Recife/PE ou Olinda/PE; Recife/PE", [("recife", "PE"), ("olinda", "PE")]),
    ],
)
def test_cidades_no_texto(titulo: str, descricao: str, esperado: list[tuple[str, str]]) -> None:
    assert cidades_no_texto(replace(BOA, titulo=titulo, descricao=descricao)) == esperado


def test_cidade_diferente_no_texto_so_avisa_quando_muda_a_decisao() -> None:
    assert julgar(descricao="Unidade Boa Viagem, Recife/PE").alertas == ()
    av = julgar(cidade="Londrina", estado="PR", descricao="Agência Higienópolis/PR")
    assert av.situacao == "descartada" and av.alertas == ()


def test_cidade_aceita_com_uf_de_outro_estado() -> None:
    perfil = {
        "localizacao": {"estado": "PE"},
        "preferencias": {
            "modalidades_aceitas": ["presencial"],
            "cidades_aceitas": ["Petrolina", "Juazeiro-BA"],
        },
    }
    criterios = criterios_de(perfil)
    assert criterios.cidades == {("petrolina", "PE"), ("juazeiro", "BA")}
    vaga = replace(BOA, cidade="Juazeiro", estado="BA")
    assert avaliar(vaga, criterios, HOJE).situacao == "candidata"
    assert avaliar(replace(vaga, estado="CE"), criterios, HOJE).situacao == "descartada"
    assert avaliar(replace(vaga, cidade="Petrolina", estado="BA"), criterios, HOJE).situacao == "descartada"


def test_remoto_nao_precisa_de_cidade() -> None:
    assert julgar(modalidade="remoto", cidade="").situacao == "candidata"


def test_perfil_vazio_nao_descarta_por_preferencia() -> None:
    av = avaliar(replace(BOA, contrato="PJ", modalidade="hibrido"), criterios_de({}), HOJE)
    assert av.descarte == ()
    assert av.alertas == ("vaga hibrido: o perfil não tem cidades aceitas",)


def test_criterios_ignoram_valores_estranhos() -> None:
    c = criterios_de({"preferencias": "x", "salario_minimo": True, "palavras_eliminatorias": "comissão"})
    assert c.regimes == frozenset() and c.salario_minimo is None and c.palavras_eliminatorias == ()


@pytest.mark.parametrize(
    ("descricao", "esperado"),
    [
        ("Salário: R$ 1.800,00", 1800.0),
        ("Remuneração de R$1500 + benefícios", 1500.0),
        ("Bolsa-auxílio de R$ 1.300,00 e vale-transporte", 1300.0),
        ("Salário compatível com o mercado. Vale de R$ 30,00", None),
        ("Salário R$ 50", None),
        ("Sem valores", None),
        # por hora, dia, semana ou ano vira por mês (220 h, 22 dias, 4,3 semanas)
        ("Salário: R$ 25,00 por hora", 5500.0),
        ("Remuneração R$ 12/h", 2640.0),
        ("Salário de R$ 150,00 por dia", 3300.0),
        ("Remuneração: R$ 90 a diária", 1980.0),
        ("Salário R$ 500 semanal", 2150.0),
        ("Salário anual de R$ 36.000,00 por ano", 3000.0),
        ("Salário: R$ 2.000 por mês", 2000.0),
        ("Salário: R$ 1.900 + R$ 30 por dia de vale", 1900.0),
        # benefício por dia não é salário, e "horário" não é "hora"
        ("Salário compatível + vale-transporte de R$ 20 por dia", None),
        ("Bolsa-auxílio + R$ 25 por dia de VT", None),
        ("Salário: R$ 1.500 horário comercial", 1500.0),
    ],
)
def test_salario_informado(descricao: str, esperado: float | None) -> None:
    assert salario_informado(replace(BOA, descricao=descricao)) == esperado


def test_republicada_na_mesma_fonte_vira_alerta() -> None:
    antiga = replace(BOA, id="gupy:0", link="https://loja.gupy.io/jobs/0", publicada_em="2026-11-20")
    perto = replace(BOA, id="gupy:2", link="https://loja.gupy.io/jobs/2", publicada_em="2026-12-05")
    na_99jobs = replace(
        BOA, id="99jobs:9", fonte="99jobs", link="https://99jobs.com/9", publicada_em="2026-10-01"
    )
    _, repetidas = separar_repetidas([BOA, antiga, na_99jobs])
    assert republicadas(repetidas) == {
        "gupy:1": "vaga republicada: a mesma vaga já tinha sido anunciada em 2026-11-20; "
        "pode ser vaga que nunca fecha, confira"
    }
    _, repetidas = separar_repetidas([BOA, perto, replace(antiga, publicada_em="")])
    assert republicadas(repetidas) == {}  # 5 dias de diferença (duas vagas iguais abertas) não conta
    assert republicadas([(replace(antiga, publicada_em="ontem"), BOA)]) == {}


def _recortes(modalidades: list[str], cidades: list[str], estado: str = "PE") -> tuple[Recorte, ...]:
    perfil = {
        "localizacao": {"estado": estado},
        "preferencias": {"modalidades_aceitas": modalidades, "cidades_aceitas": cidades},
    }
    return recortes_da_busca(criterios_de(perfil))


def test_recortes_da_busca() -> None:
    remoto = Recorte(frozenset({"remoto"}))
    assert _recortes(["remoto"], []) == (remoto,)
    assert _recortes(["remoto", "presencial"], ["Recife"]) == (
        remoto,
        Recorte(frozenset({"presencial"}), "Pernambuco", ("recife",)),
    )
    cidades = ["Recife", "Natal - RN", "São Paulo-SP", "Jaboatão dos Guararapes"]
    no_local = frozenset({"hibrido", "presencial"})
    assert _recortes(["remoto", "hibrido", "presencial"], cidades) == (
        remoto,
        Recorte(no_local, "Pernambuco", ("jaboatao dos guararapes", "recife")),
        Recorte(no_local, "Rio Grande do Norte", ("natal",)),
        Recorte(no_local, "São Paulo", ("sao paulo",)),
    )
    assert _recortes(["presencial"], ["Recife"]) == (
        Recorte(frozenset({"presencial"}), "Pernambuco", ("recife",)),
    )
    # sem cidades, ou cidade sem estado conhecido: a busca de sempre, sem estado
    assert _recortes(["remoto", "presencial"], []) == (Recorte(frozenset({"remoto", "presencial"})),)
    assert _recortes(["hibrido"], ["Recife"], estado="") == (Recorte(frozenset({"hibrido"})),)
    assert _recortes([], []) == (Recorte(),)


def test_recortes_levam_niveis_e_contratos() -> None:
    perfil = {
        "preferencias": {
            "modalidades_aceitas": ["remoto"],
            "niveis": ["junior", "x"],
            "regimes_aceitos": ["CLT"],
        }
    }
    [recorte] = recortes_da_busca(criterios_de(perfil))
    assert (recorte.niveis, recorte.regimes) == (frozenset({"junior"}), frozenset({"CLT"}))
    assert juntar_recortes([recorte]).niveis == frozenset({"junior"})


def test_vagas_afirmativas() -> None:
    afirmativas = criterios_de({**PERFIL, "pcd": True, "vagas_afirmativas": True})
    assert avaliar(replace(BOA, pcd=False), afirmativas, HOJE).descarte == (
        "vaga não aberta a PcD, e a pessoa pediu só vagas afirmativas",
    )
    assert avaliar(replace(BOA, pcd=True), afirmativas, HOJE).situacao == "candidata"
    assert avaliar(replace(BOA, pcd=None), afirmativas, HOJE).situacao == "candidata"  # a fonte não diz
    assert julgar(pcd=False).situacao == "candidata"  # sem o pedido, nada muda
    assert all(r.so_pcd for r in recortes_da_busca(afirmativas))
    assert juntar_recortes(recortes_da_busca(afirmativas)).so_pcd
    assert not any(r.so_pcd for r in recortes_da_busca(CRITERIOS))


def test_juntar_recortes() -> None:
    assert juntar_recortes(_recortes(["remoto", "hibrido", "presencial"], ["Recife"])) == Recorte()
    assert juntar_recortes(_recortes(["remoto", "hibrido"], ["Recife"])) == Recorte(
        frozenset({"remoto", "hibrido"})
    )
    assert juntar_recortes(()) == Recorte()


def test_repetidas_ficam_com_a_vaga_mais_completa() -> None:
    gupy = replace(BOA)
    na_99jobs = replace(BOA, id="99jobs:9", fonte="99jobs", link="https://99jobs.com/x/jobs/9", descricao="")
    mesmo_link = replace(BOA, id="gupy:outra")
    sem_empresa = replace(BOA, id="99jobs:7", empresa="", link="https://99jobs.com/7")
    outra_sem_empresa = replace(BOA, id="99jobs:8", empresa="", link="https://99jobs.com/8")
    unicas, repetidas = separar_repetidas([na_99jobs, gupy, mesmo_link, sem_empresa, outra_sem_empresa])
    assert [v.id for v in unicas] == ["gupy:1", "99jobs:7", "99jobs:8"]
    assert {(r.id, dona.id) for r, dona in repetidas} == {("99jobs:9", "gupy:1"), ("gupy:outra", "gupy:1")}


def test_montar_lista_respeita_o_que_a_pessoa_escreveu() -> None:
    candidata = julgar()
    verificar = julgar(link="https://v/2", descricao="")
    descartada = julgar(link="https://v/3", contrato="PJ")
    ja_candidatei = julgar(link="https://v/4", prazo="2026-12-01")
    antigas = [
        LinhaVaga(status="novo", link="https://v/3"),
        LinhaVaga(status="candidatado", nota="A", observacoes="liguei", link="https://v/4"),
        LinhaVaga(status="verificar", link="https://v/antiga", vista_primeira_vez="2026-12-01"),
        LinhaVaga(status="entrevista", link="https://v/manual-antiga"),
    ]
    linhas, novas = montar_lista(antigas, [candidata, verificar, descartada, ja_candidatei], HOJE)
    por_link = {linha.link: linha for linha in linhas}
    assert novas == 2
    assert "https://v/3" not in por_link
    assert por_link[BOA.link].status == "novo"
    assert por_link["https://v/2"].status == "verificar"
    assert por_link["https://v/2"].alertas.startswith("sem descrição")
    manual = por_link["https://v/4"]
    assert (manual.status, manual.nota, manual.observacoes) == ("candidatado", "A", "liguei")
    assert manual.alertas.startswith("descartada pelo filtro: inscrições encerradas")
    assert "https://v/antiga" not in por_link
    assert por_link["https://v/manual-antiga"].status == "entrevista"


def test_linhas_descartadas() -> None:
    linhas = linhas_descartadas([julgar(), julgar(titulo="=Vendedor externo")], [(replace(BOA, id="x"), BOA)])
    assert [linha["Motivo"] for linha in linhas] == [
        "cargo que a pessoa não quer: 'vendedor externo'",
        f"repetida (a mesma vaga está em {BOA.link})",
    ]
    assert linhas[0]["Cargo"] == "'=Vendedor externo"
    assert linhas[0]["Data"] == "2026-12-15"


def test_acumular_mantem_historico_e_junta_termos() -> None:
    antiga = replace(BOA, termos=["atendente"], coletada_em="2026-12-01T08:00:00")
    velha = replace(BOA, id="gupy:velha", coletada_em="2026-09-01T08:00:00")
    nova = replace(BOA, titulo="Atendente II", termos=["caixa"])
    resultado = acumular([antiga, velha], [nova], HOJE)
    assert [(v.id, v.titulo, v.termos) for v in resultado] == [
        ("gupy:1", "Atendente II", ["atendente", "caixa"])
    ]


def test_completar_so_preenche_o_que_falta() -> None:
    detalhe = DetalheVaga(lido_em="2026-12-15", descricao="Texto", contrato="PJ", prazo="2027-01-01")
    vaga = completar(replace(BOA, descricao="", prazo=""), detalhe)
    assert (vaga.descricao, vaga.contrato, vaga.prazo) == ("Texto", "CLT", "2027-01-01")
    assert completar(BOA, DetalheVaga(lido_em="x", sem_conteudo=True)) is BOA
    assert DetalheVaga.de_dict(detalhe.para_dict()) == detalhe
    assert DetalheVaga.de_dict({"lido_em": "x", "sem_conteudo": "sim"}).sem_conteudo is False


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        (
            "  https://empresa.gupy.io/jobs/123?origem=x#candidatar ",
            "https://empresa.gupy.io/jobs/123?origem=x",
        ),
        ("http://www.vagas.com.br/vagas/v1", "http://www.vagas.com.br/vagas/v1"),
    ],
)
def test_link_valido(texto: str, esperado: str) -> None:
    assert conferir_link(texto) == esperado


@pytest.mark.parametrize(
    "texto",
    [
        "empresa.gupy.io/jobs/1",
        "ftp://site.com/vaga",
        "file:///C:/vaga.html",
        "http://127.0.0.1/vaga",
        "http://[::1]/vaga",
        "http://localhost:8000/vaga",
        "http://intranet/vaga",
        "http://servidor.local/vaga",
    ],
)
def test_link_invalido(texto: str) -> None:
    with pytest.raises(EntradaInvalida):
        conferir_link(texto)


PREFERENCIAS: dict[str, object] = dict(PERFIL["preferencias"])  # type: ignore[call-overload]
SO_REMOTO = criterios_de({**PERFIL, "preferencias": {**PREFERENCIAS, "modalidades_aceitas": ["remoto"]}})


@pytest.mark.parametrize(
    "trecho",
    [
        "Suporte remoto e presencial a usuários.",
        "Atendimento online e presencial.",
        "Ter carro próprio para deslocamento quando necessário.",
        "Disponibilidade para ida presencial em Macaé conforme a necessidade.",
        "Técnico de campo para instalação de fibra.",
        "Experiência com Field Service.",
        "Realizar visitas técnicas.",
        "Disponibilidade para viagens.",
    ],
)
def test_remota_que_pede_presenca_nao_e_100_remota(trecho: str) -> None:
    vaga = replace(BOA, modalidade="remoto", cidade="", estado="", descricao=f"Home office. {trecho}")
    av = avaliar(vaga, SO_REMOTO, HOJE)
    assert av.situacao == "descartada"
    assert "não é 100% remota" in av.descarte[0] and "modalidade hibrido" in av.descarte[0]
    # quem aceita híbrido vê a vaga, com o aviso, e a cidade passa a valer
    av = avaliar(replace(vaga, cidade="Recife", estado="PE"), criterios_de(PERFIL), HOJE)
    assert av.situacao == "descartada"  # o perfil aceita remoto e presencial, não híbrido
    hibrido = criterios_de(
        {**PERFIL, "preferencias": {**PREFERENCIAS, "modalidades_aceitas": ["remoto", "hibrido"]}}
    )
    av = avaliar(replace(vaga, cidade="Recife", estado="PE"), hibrido, HOJE)
    assert av.situacao != "descartada"
    assert any("conta como híbrida" in a for a in av.alertas)


@pytest.mark.parametrize(
    "trecho",
    [
        "Experiência com atendimento presencial ao cliente.",
        "Atendimento presencial ao público em loja (experiência anterior).",
        "Benefícios: auxílio deslocamento e home office.",
        "Experiência com atendimento presencial.",
    ],
)
def test_remota_sem_pedido_de_presenca_continua_remota(trecho: str) -> None:
    vaga = replace(BOA, modalidade="remoto", cidade="", estado="", descricao=f"Home office. {trecho}")
    assert avaliar(vaga, SO_REMOTO, HOJE).situacao == "candidata"


@pytest.mark.parametrize(
    ("titulo", "descricao"),
    [
        ("Atendente | Home Office | Exclusiva Profissionais com deficiência - Fortaleza", ""),
        ("Atendente - Vaga exclusiva para PcD", ""),
        ("Atendente", "Esta vaga é exclusiva para pessoas com deficiência."),
        ("Atendente (PcD exclusiva)", ""),
    ],
)
def test_vaga_exclusiva_pcd(titulo: str, descricao: str) -> None:
    vaga = replace(BOA, titulo=titulo, descricao=f"{BOA.descricao} {descricao}")
    nao = avaliar(vaga, criterios_de({**PERFIL, "pcd": False}), HOJE)
    assert nao.descarte == ("vaga exclusiva para PcD (pessoa com deficiência), e a pessoa não é PcD",)
    sem_dizer = avaliar(vaga, CRITERIOS, HOJE)
    assert sem_dizer.descarte == (
        "vaga exclusiva para PcD (pessoa com deficiência), e o perfil não diz que a pessoa é PcD",
    )
    sim = avaliar(vaga, criterios_de({**PERFIL, "pcd": True}), HOJE)
    assert sim.descarte == () and not any("PcD" in a for a in sim.alertas)


def test_vaga_afirmativa_pcd_nao_e_exclusiva() -> None:
    vaga = replace(BOA, titulo="Atendente - vaga afirmativa para PcD")
    av = avaliar(vaga, criterios_de({**PERFIL, "pcd": False}), HOJE)
    assert av.descarte == ()
    assert av.alertas == ("vaga afirmativa ou exclusiva para PcD (pessoa com deficiência): confira",)


def test_forma_remota_de_uma_tarefa_nao_e_modalidade() -> None:
    texto = "Dar suporte a outras unidades do grupo de forma remota ou presencialmente."
    vaga = replace(BOA, descricao=f"{BOA.descricao} {texto}")
    assert avaliar(vaga, SO_REMOTO, HOJE).situacao == "descartada"
    remota = replace(BOA, modalidade="", cidade="", estado="", descricao="Forma de trabalho: remoto.")
    assert avaliar(remota, SO_REMOTO, HOJE).situacao == "candidata"


@pytest.mark.parametrize(
    "texto",
    ["Todos os colaboradores trabalham em Home Office.", "Buscamos alguém para trabalhar em home office."],
)
def test_trabalhar_em_home_office_e_remoto(texto: str) -> None:
    vaga = replace(BOA, modalidade="", cidade="", estado="", descricao=texto)
    assert avaliar(vaga, SO_REMOTO, HOJE).situacao == "candidata"


def test_estagio_de_outro_nivel_sai() -> None:
    """Estágio é do nível que a pessoa cursa: quem está na faculdade não faz estágio de nível médio."""
    medio = replace(BOA, titulo="Estágio de Nível Médio", contrato="estagio")
    na_faculdade = criterios_de({**PERFIL, "escolaridade": {"nivel": "superior_cursando"}})
    assert avaliar(medio, na_faculdade, HOJE).descarte == (
        "estágio de nível médio, e a pessoa está no nível superior",
    )
    no_medio = criterios_de({**PERFIL, "escolaridade": {"nivel": "medio_incompleto"}})
    assert avaliar(medio, no_medio, HOJE).descarte == ()
    superior = replace(medio, titulo="Estágio Superior em Atendimento")
    assert avaliar(superior, no_medio, HOJE).situacao == "descartada"
    assert avaliar(superior, na_faculdade, HOJE).descarte == ()
