from datetime import date
from pathlib import Path

import pytest

from jobfinder.dominio.controle import EstadoFonte, motivo_para_pular
from jobfinder.dominio.erros import EntradaInvalida, PessoaNaoEncontrada
from jobfinder.dominio.lista_vagas import (
    COLUNAS,
    STATUS_DESCARTADA,
    LinhaVaga,
    descartada_pela_pessoa,
    linha_de_csv,
    linha_para_csv,
    mesclar,
    proteger_formula,
)
from jobfinder.dominio.pessoa import Pessoa, SituacaoDaPasta, escolher_id, etapa, id_livre
from jobfinder.dominio.texto import formatar_reais, gerar_id, limpar, texto_de_html, uf
from jobfinder.dominio.vaga import Vaga

HOJE = date(2026, 12, 15)


class TestTexto:
    def test_gerar_id_tira_acentos_e_espacos(self) -> None:
        assert gerar_id("  Maria José da Silva ") == "maria-jose-da-silva"

    @pytest.mark.parametrize(
        ("entrada", "esperado"),
        [("São Paulo", "SP"), ("rio grande do sul", "RS"), ("sp", "SP"), ("", ""), ("Lisboa", "Lisboa")],
    )
    def test_uf(self, entrada: str, esperado: str) -> None:
        assert uf(entrada) == esperado

    def test_limpar_e_html(self) -> None:
        assert limpar("  a \n b ") == "a b"
        assert texto_de_html("<p>A &amp; B</p>") == "A & B"

    def test_formatar_reais(self) -> None:
        assert formatar_reais(2500) == "R$ 2.500,00"


class TestPessoa:
    def test_id_livre_sem_conflito(self) -> None:
        assert id_livre("Ana Lima", set()) == ("ana-lima", False)

    def test_id_livre_com_conflito(self) -> None:
        assert id_livre("Ana Lima", {"ana-lima", "ana-lima-2"}) == ("ana-lima-3", True)

    def test_id_livre_nome_invalido(self) -> None:
        with pytest.raises(EntradaInvalida):
            id_livre("!!!", set())

    def test_escolher_por_comeco(self) -> None:
        assert escolher_id("ana", {"ana-lima", "bruno"}) == "ana-lima"

    def test_escolher_ambiguo(self) -> None:
        with pytest.raises(EntradaInvalida):
            escolher_id("ana", {"ana-lima", "ana-souza"})

    def test_escolher_inexistente(self) -> None:
        with pytest.raises(PessoaNaoEncontrada):
            escolher_id("carla", {"ana-lima"})

    @pytest.mark.parametrize(
        ("situacao", "texto"),
        [
            (SituacaoDaPasta(True, True, True, True), "perfil pronto, com vagas"),
            (SituacaoDaPasta(True, True, False, True), "perfil pronto, falta buscar vagas (jf.py buscar)"),
            (SituacaoDaPasta(False, False, False, True), "currículo enviado, falta rodar /setup"),
            (
                SituacaoDaPasta(False, False, False, True, tem_formulario=True),
                "formulário gerado, falta responder e rodar jf.py preferencias",
            ),
            (
                SituacaoDaPasta(True, False, False, True, tem_formulario=True),
                "preferências gravadas, falta terminar o /setup (perfilador)",
            ),
            (SituacaoDaPasta(False, False, False, False), "falta colocar o currículo em entrada/"),
        ],
    )
    def test_etapa(self, situacao: SituacaoDaPasta, texto: str) -> None:
        assert etapa(situacao) == texto


class TestControle:
    def test_roda_quando_nunca_rodou(self) -> None:
        assert motivo_para_pular(EstadoFonte(), HOJE) is None

    def test_sem_limite_por_dia(self) -> None:
        assert motivo_para_pular(EstadoFonte(ultima_rodada="2026-12-15"), HOJE) is None

    def test_bloqueio_vale_so_no_dia(self) -> None:
        assert motivo_para_pular(EstadoFonte(bloqueada_em="2026-12-15", motivo="429"), HOJE)
        assert motivo_para_pular(EstadoFonte(bloqueada_em="2026-12-14"), HOJE) is None

    def test_desligada_nao_roda_mais(self) -> None:
        assert motivo_para_pular(EstadoFonte(desligada="2026-12-01"), HOJE)

    def test_ida_e_volta_em_dict(self) -> None:
        estado = EstadoFonte(ultima_rodada="2026-12-15")
        assert EstadoFonte.de_dict(estado.para_dict()) == estado
        assert estado.para_dict() == {"ultima_rodada": "2026-12-15"}


class TestVaga:
    def test_ida_e_volta(self, vaga: Vaga) -> None:
        assert Vaga.de_dict(vaga.para_dict()) == vaga

    def test_campos_obrigatorios(self) -> None:
        with pytest.raises(ValueError, match="link"):
            Vaga.de_dict({"id": "x", "fonte": "f", "titulo": "t", "empresa": "e", "pagina_busca": "p"})

    def test_ignora_campos_desconhecidos_e_converte_tipos(self, vaga: Vaga) -> None:
        dados = vaga.para_dict() | {"extra": 1, "pcd": "sim", "termos": "x"}
        nova = Vaga.de_dict(dados)
        assert nova.pcd is None
        assert nova.termos == []


class TestListaVagas:
    @pytest.mark.parametrize("texto", ["=HYPERLINK(1)", "+1", "-2", "@a"])
    def test_protege_formula(self, texto: str) -> None:
        assert proteger_formula(texto) == "'" + texto

    def test_nao_mexe_em_texto_normal(self) -> None:
        assert proteger_formula("Atendente") == "Atendente"

    def test_colunas_manuais_nao_sao_protegidas(self) -> None:
        linha = LinhaVaga(cargo="=mal", observacoes="- ligar amanhã", link="https://x")
        csv_ = linha_para_csv(linha)
        assert csv_["Cargo"] == "'=mal"
        assert csv_["Observações"] == "- ligar amanhã"
        assert list(csv_) == list(COLUNAS)

    def test_csv_ida_e_volta(self) -> None:
        linha = LinhaVaga(status="novo", cargo="Atendente", link="https://x")
        assert linha_de_csv(linha_para_csv(linha)) == linha

    def test_mesclar_preserva_manuais_e_conta_novas(self, vaga: Vaga) -> None:
        antiga = LinhaVaga(
            status="candidatado",
            observacoes="liguei",
            nota="B",
            link=vaga.link,
            vista_primeira_vez="2026-12-01",
        )
        outra = Vaga.de_dict(vaga.para_dict() | {"id": "gupy:2", "link": "https://exemplo/2"})
        linhas, novas = mesclar([antiga], [vaga, outra], HOJE)
        por_link = {linha.link: linha for linha in linhas}
        assert novas == 1
        mantida = por_link[vaga.link]
        assert (mantida.status, mantida.observacoes, mantida.nota) == ("candidatado", "liguei", "B")
        assert mantida.vista_primeira_vez == "2026-12-01"
        assert mantida.uf == "SP"
        assert por_link["https://exemplo/2"].status == "novo"

    def test_mesclar_ignora_vaga_sem_link_e_mantem_antigas(self, vaga: Vaga) -> None:
        sem_link = Vaga.de_dict(vaga.para_dict() | {"link": ""})
        linhas, novas = mesclar([LinhaVaga(link="https://antiga")], [sem_link], HOJE)
        assert [linha.link for linha in linhas] == ["https://antiga"]
        assert novas == 0


def test_pessoa_guarda_pasta() -> None:
    assert Pessoa("a", "A", Path("x")).pasta == Path("x")


def test_descartada_pela_pessoa() -> None:
    assert descartada_pela_pessoa(STATUS_DESCARTADA) and descartada_pela_pessoa("Descartei")
    assert not descartada_pela_pessoa("candidatado") and not descartada_pela_pessoa("")
