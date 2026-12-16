from dataclasses import replace

import pytest

from jobfinder.dominio.descricao import clareza, empresa_identificada, enxugar, itens_explicados
from jobfinder.dominio.vaga import Vaga

VAGA = Vaga(
    id="gupy:1",
    fonte="gupy",
    titulo="Atendente de SAC",
    empresa="Empresa Boa",
    link="https://boa.gupy.io/job/1",
    pagina_busca="p",
)


class TestEnxugar:
    GUPY = (
        "Somos uma empresa com 30 anos de mercado. Buscamos pessoas com experiência em vendas. "
        "Responsabilidades e atribuições💪 Atender beneficiários do plano de saúde por telefone;"
        "Auxílio nas rotinas administrativas;Realizar a inclusão de dados no sistema."
        "Requisitos e qualificações Ensino médio completo."
        "Informações adicionais🍕 Vale refeição;Plano de saúde;Escala 6x1, horário das 8h às 14h."
        "Venha fazer parte do nosso time incrível!"
    )

    def test_gupy_corta_so_fora_de_tarefas_e_requisitos(self) -> None:
        enxuto = enxugar(self.GUPY)
        assert "💪" not in enxuto and "🍕" not in enxuto
        # antes e depois do trecho protegido: saem benefícios e cultura, fica o que importa
        assert "30 anos de mercado" not in enxuto and "Venha fazer parte" not in enxuto
        assert "Vale refeição" not in enxuto and "Escala 6x1" in enxuto
        assert "Buscamos pessoas com experiência em vendas." in enxuto
        # tarefas e requisitos ficam inteiros, mesmo com "plano de saúde", "auxílio" e "inclusão"
        for tarefa in (
            "plano de saúde por telefone",
            "Auxílio nas rotinas",
            "inclusão de dados",
            "Ensino médio",
        ):
            assert tarefa in enxuto

    def test_sem_titulos_da_gupy_so_tira_emojis(self) -> None:
        texto = "Vale refeição. 🍕 Somos uma empresa incrível."
        assert enxugar(texto) == "Vale refeição. Somos uma empresa incrível."

    @pytest.mark.parametrize("trecho", ["Salário de R$ 1.800,00.", "Envie para rh@empresa.com.br hoje."])
    def test_nao_corta_numeros_nem_enderecos(self, trecho: str) -> None:
        assert trecho in enxugar(f"{trecho} Responsabilidades e atribuições x. Informações adicionais y.")


class TestClareza:
    def test_vaga_completa(self) -> None:
        vaga = replace(
            VAGA,
            cidade="Belém",
            contrato="CLT",
            descricao=(
                "Atividades: atender clientes. Requisitos: ensino médio. Horário: 8h às 14h. "
                "Benefícios: vale transporte. Salário de R$ 1.800,00."
            ),
        )
        assert len(itens_explicados(vaga)) == 7 and clareza(vaga) == 10

    def test_vaga_vazia(self) -> None:
        assert itens_explicados(VAGA) == [] and clareza(VAGA) == 0

    def test_campos_do_site_contam(self) -> None:
        vaga = replace(VAGA, modalidade="remoto", contrato="CLT", salario="R$ 2.000,00")
        assert itens_explicados(vaga) == ["salário", "local", "contrato"]
        assert clareza(vaga) == 4


class TestEmpresa:
    def test_identificada(self) -> None:
        assert empresa_identificada(VAGA)

    @pytest.mark.parametrize("nome", ["", "Empresa não divulgada", "Não informada"])
    def test_sem_nome(self, nome: str) -> None:
        assert not empresa_identificada(replace(VAGA, empresa=nome))

    def test_alerta_do_filtro(self) -> None:
        assert not empresa_identificada(VAGA, ["empresa não identificada ('X'): confira"])
