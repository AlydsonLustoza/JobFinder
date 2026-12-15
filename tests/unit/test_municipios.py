import csv
from dataclasses import replace
from datetime import date
from importlib.resources import files

import pytest

from jobfinder.dominio.filtros import avaliar, criterios_de
from jobfinder.dominio.municipios import ler_municipios, local_no_titulo, municipios_no_titulo, ordem_da_lista
from jobfinder.dominio.vaga import Vaga
from jobfinder.infra.municipios import carregar_municipios

LISTA = ler_municipios(
    """# exemplo
nome;uf;regiao_imediata
Recife;PE;Recife
Paulista;PE;Recife
Paulista;PB;Pombal
Presidente Prudente;SP;Presidente Prudente
Campos do Jordão;SP;São José dos Campos
Ferraz de Vasconcelos;SP;São Paulo
Leopoldina;MG;Muriaé
Santo Amaro;BA;Salvador
São Paulo;SP;São Paulo
Barra Funda;RS;Passo Fundo
Jardim;CE;Juazeiro do Norte
Jardim;MS;Jardim
Marabá;PA;Marabá
inválida;XX;
"""
)
HOJE = date(2026, 12, 15)


def test_ler_municipios() -> None:
    assert LISTA["paulista"] == {"PE", "PB"}
    assert LISTA["campos do jordao"] == {"SP"}
    assert "invalida" not in LISTA


@pytest.mark.parametrize(
    ("titulo", "esperado"),
    [
        ("Auxiliar Administrativo - Marabá", [("maraba", "PA")]),
        ("Assistente | Campos do Jordão - SP", [("campos do jordao", "SP")]),
        ("Atendente de drogaria dsp filial presidente prude viii", [("presidente prudente", "SP")]),
        ("Auxiliar administrativo pcd hospital ferraz de vasconcelos", [("ferraz de vasconcelos", "SP")]),
        ("Auxiliar (Paulista)", [("paulista", "")]),  # existe em dois estados
        ("Auxiliar - Paulista/PE", [("paulista", "PE")]),
        ("Auxiliar - Recife - SP", []),  # não existe Recife em SP
        ("Atendente de Cafeteira - Vila Leopoldina", []),  # bairro
        ("Atendente (Parque Santo Amaro - São Paulo/SP)", [("sao paulo", "SP")]),
        ("Estágio | Barra Funda/SP", []),  # Barra Funda só existe no RS
        ("Atendente filial jardim iii", [("jardim", "")]),
        ("Auxiliar Administrativo", []),
        ("Atendente filial nova jerusalem", []),
    ],
)
def test_municipios_no_titulo(titulo: str, esperado: list[tuple[str, str]]) -> None:
    assert municipios_no_titulo(titulo, LISTA) == esperado


def test_sem_lista_nao_acha_nada() -> None:
    assert municipios_no_titulo("Auxiliar - Marabá", {}) == []


@pytest.mark.parametrize(
    ("titulo", "esperado"),
    [
        ("Atendente de drogaria sem experiencia dsp filial jardim florestal", "filial jardim florestal"),
        ("Assistente - Agência Mercedes PR", "Agência Mercedes PR"),
        ("Auxiliar Administrativo", ""),
    ],
)
def test_local_no_titulo(titulo: str, esperado: str) -> None:
    assert local_no_titulo(titulo) == esperado


VAGA = Vaga(
    id="99jobs:1",
    fonte="99jobs",
    titulo="Atendente",
    empresa="Drogaria",
    link="https://x/1",
    pagina_busca="p",
    modalidade="presencial",
    descricao="Atender clientes.",
)
PERFIL = {
    "localizacao": {"estado": "PE"},
    "preferencias": {"modalidades_aceitas": ["presencial"], "cidades_aceitas": ["Recife", "Paulista"]},
}


@pytest.mark.parametrize(
    ("mudancas", "situacao", "trecho"),
    [
        # sem cidade no campo: a cidade do título vale como o campo
        (
            {"titulo": "Atendente filial presidente prude viii"},
            "descartada",
            "Presidente Prudente-SP (pelo título)",
        ),
        ({"titulo": "Atendente - Paulista/PE"}, "candidata", ""),
        # bairro: não dá para saber a cidade, então pede para conferir e mostra o local
        ({"titulo": "Atendente filial jardim florestal"}, "verificar", "'filial jardim florestal'"),
        # nome em dois estados, sem UF: não decide
        ({"titulo": "Atendente (Paulista)"}, "verificar", "sem cidade informada"),
        # campo e título diferentes, e a decisão muda: confere
        (
            {"titulo": "Atendente ame Ferraz de Vasconcelos", "cidade": "Recife", "estado": "PE"},
            "verificar",
            "o campo diz Recife-PE, mas o texto fala em Ferraz de Vasconcelos-SP",
        ),
        # o título confirma a cidade do campo: o resto é bairro
        (
            {"titulo": "Atendente (Santo Amaro - Recife/PE)", "cidade": "Recife", "estado": "PE"},
            "candidata",
            "",
        ),
    ],
)
def test_cidade_pelo_titulo(mudancas: dict[str, object], situacao: str, trecho: str) -> None:
    av = avaliar(replace(VAGA, **mudancas), criterios_de(PERFIL, LISTA), HOJE)  # type: ignore[arg-type]
    assert av.situacao == situacao, (av.descarte, av.alertas)
    assert trecho in " ".join(av.descarte + av.alertas)


def test_lista_do_ibge_no_pacote() -> None:
    lista = carregar_municipios()
    assert len(lista) > 5000
    assert lista["presidente prudente"] == {"SP"}
    assert {"PE", "PB"} <= lista["paulista"]


def test_ordem_da_lista() -> None:
    nomes = [
        ("Olho d'Água Grande", "AL"),
        ("Mâncio Lima", "AC"),
        ("Marechal Thaumaturgo", "AC"),
        ("Manaus", "AM"),
    ]
    nomes += [("Macapá", "AP"), ("Olho d'Água das Flores", "AL")]
    assert sorted(nomes, key=lambda x: ordem_da_lista(*x)) == [
        ("Mâncio Lima", "AC"),
        ("Marechal Thaumaturgo", "AC"),
        ("Olho d'Água das Flores", "AL"),
        ("Olho d'Água Grande", "AL"),
        ("Macapá", "AP"),  # Amapá vem antes de Amazonas
        ("Manaus", "AM"),
    ]


def test_arquivo_do_ibge_esta_em_ordem() -> None:
    arquivo = files("jobfinder.dados").joinpath("municipios.csv").read_text(encoding="utf-8")
    linhas = [linha for linha in arquivo.splitlines() if linha and not linha.startswith("#")]
    registros = [(r["nome"], r["uf"]) for r in csv.DictReader(linhas, delimiter=";")]
    assert registros == sorted(registros, key=lambda x: ordem_da_lista(*x))
