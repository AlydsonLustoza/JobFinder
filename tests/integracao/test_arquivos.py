"""Testes de integração com arquivos de verdade (em pasta temporária)."""

from datetime import date, datetime
from pathlib import Path

import docx
import pytest

from jobfinder.dominio.controle import EstadoFonte
from jobfinder.dominio.erros import (
    ArquivoEmUso,
    CurriculoNaoEncontrado,
    EntradaInvalida,
    PerfilAusente,
    PessoaNaoEncontrada,
    SemPessoaAtiva,
)
from jobfinder.dominio.lista_vagas import LinhaVaga
from jobfinder.dominio.vaga import Vaga
from jobfinder.infra.armazem_vagas import ArmazemVagasArquivos
from jobfinder.infra.arquivos import gravar_yaml, ler_json, ler_yaml
from jobfinder.infra.documentos import docx_para_texto, pdf_para_texto
from jobfinder.infra.repositorio_pessoas import RepositorioPessoasArquivos
from jobfinder.servicos import pessoas
from tests.pdf_simples import pdf_com_texto

HOJE = date(2026, 12, 15)
CONVERSORES = {".docx": docx_para_texto, ".pdf": pdf_para_texto}


@pytest.fixture
def repo(tmp_path: Path) -> RepositorioPessoasArquivos:
    return RepositorioPessoasArquivos(tmp_path)


class TestPessoas:
    def test_cadastrar_cria_pastas_e_ativa(self, repo: RepositorioPessoasArquivos) -> None:
        pessoa, conflito = pessoas.cadastrar(repo, " Ana Lima ", HOJE)
        assert (pessoa.id, pessoa.nome, conflito) == ("ana-lima", "Ana Lima", False)
        for sub in ("entrada", "vagas/bruto", "candidaturas", "info.yml", "acompanhamento.md"):
            assert (pessoa.pasta / sub).exists()
        assert ler_yaml(pessoa.pasta / "info.yml") == {"nome": "Ana Lima", "criado_em": "2026-12-15"}
        assert pessoas.exigir_ativa(repo).id == "ana-lima"

    def test_nome_repetido_ganha_sufixo(self, repo: RepositorioPessoasArquivos) -> None:
        pessoas.cadastrar(repo, "Ana Lima", HOJE)
        pessoa, conflito = pessoas.cadastrar(repo, "Ana Lima", HOJE)
        assert (pessoa.id, conflito) == ("ana-lima-2", True)

    def test_listar_e_usar(self, repo: RepositorioPessoasArquivos) -> None:
        pessoas.cadastrar(repo, "Ana Lima", HOJE)
        pessoas.cadastrar(repo, "Bruno Reis", HOJE)
        assert pessoas.usar(repo, "ana").id == "ana-lima"
        itens = pessoas.listar(repo)
        assert [(i.pessoa.id, i.ativa) for i in itens] == [("ana-lima", True), ("bruno-reis", False)]
        assert itens[0].etapa == "falta colocar o currículo em entrada/"

    def test_sem_pessoa_ativa(self, repo: RepositorioPessoasArquivos) -> None:
        with pytest.raises(SemPessoaAtiva):
            pessoas.exigir_ativa(repo)
        repo.definir_ativa("sumiu")
        with pytest.raises(SemPessoaAtiva):
            pessoas.exigir_ativa(repo)

    def test_id_que_sai_da_pasta_e_recusado(self, repo: RepositorioPessoasArquivos) -> None:
        with pytest.raises(PessoaNaoEncontrada):
            repo.carregar("../fora")

    def test_perfil_nome_e_etapa(self, repo: RepositorioPessoasArquivos) -> None:
        pessoa, _ = pessoas.cadastrar(repo, "Ana Lima", HOJE)
        with pytest.raises(PerfilAusente):
            pessoas.validar(repo, pessoa)
        gravar_yaml(pessoa.pasta / "perfil.yml", {"nome": "Ana L.", "cargos_desejados": ["Atendente"]})
        (pessoa.pasta / "curriculo-base.md").write_text("# CV", encoding="utf-8")
        assert repo.carregar("ana-lima").nome == "Ana L."
        assert not pessoas.validar(repo, pessoa).ok
        assert pessoas.resumo(repo, pessoa)[0] == "Pessoa: Ana L."
        assert pessoas.etapa_de(repo, pessoa) == "perfil pronto, falta buscar vagas (jf.py buscar)"

    def test_curriculo(self, repo: RepositorioPessoasArquivos) -> None:
        pessoa, _ = pessoas.cadastrar(repo, "Ana Lima", HOJE)
        with pytest.raises(CurriculoNaoEncontrado):
            pessoas.preparar_curriculo(repo, pessoa, CONVERSORES)
        doc = docx.Document()
        doc.add_paragraph("Experiência: atendimento")
        tabela = doc.add_table(rows=1, cols=2)
        tabela.rows[0].cells[0].text, tabela.rows[0].cells[1].text = "Empresa X", "2023"
        doc.save(str(pessoa.pasta / "entrada" / "cv.docx"))
        (pessoa.pasta / "entrada" / "analise.md").write_text("gerado", encoding="utf-8")
        preparado = pessoas.preparar_curriculo(repo, pessoa, CONVERSORES)
        assert preparado.caminho.name == "curriculo.txt"
        assert preparado.aviso is None
        assert preparado.caminho.read_text(encoding="utf-8") == "Experiência: atendimento\nEmpresa X | 2023"
        (pessoa.pasta / "entrada" / "outro.pdf").write_bytes(b"%PDF")
        with pytest.raises(CurriculoNaoEncontrado, match="mais de um"):
            pessoas.preparar_curriculo(repo, pessoa, CONVERSORES)

    def test_curriculo_em_texto_e_usado_direto(self, repo: RepositorioPessoasArquivos) -> None:
        pessoa, _ = pessoas.cadastrar(repo, "Ana Lima", HOJE)
        cv = pessoa.pasta / "entrada" / "cv.md"
        cv.write_text("# CV", encoding="utf-8")
        assert pessoas.preparar_curriculo(repo, pessoa, CONVERSORES).caminho == cv

    def test_curriculo_em_pdf(self, repo: RepositorioPessoasArquivos) -> None:
        pessoa, _ = pessoas.cadastrar(repo, "Ana Lima", HOJE)
        linhas = ["Ana Lima - São Paulo - SP", "Formação: Administração (cursando)"] + [
            f"Experiência {i}: atendimento ao público e organização de documentos" for i in range(8)
        ]
        (pessoa.pasta / "entrada" / "cv.pdf").write_bytes(pdf_com_texto(linhas))
        preparado = pessoas.preparar_curriculo(repo, pessoa, CONVERSORES)
        assert preparado.aviso is None
        texto = preparado.caminho.read_text(encoding="utf-8")
        assert preparado.caminho.name == "curriculo.txt"
        assert "Formação: Administração (cursando)" in texto

    def test_pdf_escaneado_vai_direto_para_a_ia(self, repo: RepositorioPessoasArquivos) -> None:
        pessoa, _ = pessoas.cadastrar(repo, "Ana Lima", HOJE)
        cv = pessoa.pasta / "entrada" / "cv.pdf"
        cv.write_bytes(pdf_com_texto([]))
        preparado = pessoas.preparar_curriculo(repo, pessoa, CONVERSORES)
        assert preparado.caminho == cv
        assert preparado.aviso and "imagem" in preparado.aviso
        assert not (pessoa.pasta / "entrada" / "curriculo.txt").exists()

    def test_pdf_estragado(self, repo: RepositorioPessoasArquivos) -> None:
        pessoa, _ = pessoas.cadastrar(repo, "Ana Lima", HOJE)
        (pessoa.pasta / "entrada" / "cv.pdf").write_bytes(b"%PDF-1.4 isto nao e um pdf")
        with pytest.raises(EntradaInvalida, match="Não consegui ler o PDF"):
            pessoas.preparar_curriculo(repo, pessoa, CONVERSORES)

    def test_arquivos_nao_saem_da_pasta_da_pessoa(self, repo: RepositorioPessoasArquivos) -> None:
        pessoa, _ = pessoas.cadastrar(repo, "Ana Lima", HOJE)
        repo.gravar_texto(pessoa, "entrada/nota.md", "oi")
        assert repo.ler_texto(pessoa, "entrada/nota.md") == "oi"
        assert repo.ler_texto(pessoa, "entrada/nada.md") is None
        for caminho in ("../outra/perfil.yml", "../../.pessoa-ativa", "."):
            with pytest.raises(EntradaInvalida):
                repo.gravar_texto(pessoa, caminho, "x")
        (pessoa.pasta / "entrada" / "ruim.yml").write_text("- a\n- b\n", encoding="utf-8")
        with pytest.raises(EntradaInvalida):
            repo.ler_yaml(pessoa, "entrada/ruim.yml")
        (pessoa.pasta / "entrada" / "quebrado.yml").write_text("a: [\n", encoding="utf-8")
        with pytest.raises(EntradaInvalida):
            repo.ler_yaml(pessoa, "entrada/quebrado.yml")


class TestArmazem:
    def test_controle_bruto_e_lista(self, tmp_path: Path) -> None:
        armazem = ArmazemVagasArquivos(tmp_path / "vagas", ["gupy", "99jobs"])
        assert armazem.ler_controle() == {}
        armazem.gravar_controle({"gupy": EstadoFonte(ultima_rodada="2026-12-15")})
        assert armazem.ler_controle() == {"gupy": EstadoFonte(ultima_rodada="2026-12-15")}

        vaga = Vaga("gupy:1", "gupy", "=Atendente", "E", "https://v/1", "p", termos=["a"])
        armazem.gravar_bruto("gupy", ["a"], [vaga], datetime(2026, 12, 15, 9))
        dados = ler_json(tmp_path / "vagas" / "bruto" / "gupy.json")
        assert dados["coletada_em"] == "2026-12-15T09:00:00"
        assert armazem.todas_as_vagas() == [vaga]

        armazem.gravar_lista(
            [LinhaVaga(status="novo", cargo="=Atendente", observacoes="-ok", link="https://v/1")]
        )
        bruto = armazem.arquivo_da_lista.read_bytes()
        assert bruto.startswith(b"\xef\xbb\xbf")  # BOM: o Excel reconhece os acentos
        assert b"Nota;Status;Alertas;Cargo" in bruto
        assert "'=Atendente" in bruto.decode("utf-8-sig")
        [linha] = armazem.ler_lista()
        assert (linha.cargo, linha.observacoes) == ("'=Atendente", "-ok")
        assert (tmp_path / "vagas" / "descartadas.csv").exists()

    def test_vaga_estragada_e_ignorada(self, tmp_path: Path) -> None:
        bruto = tmp_path / "vagas" / "bruto"
        bruto.mkdir(parents=True)
        (bruto / "gupy.json").write_text('{"vagas": [{"id": "x"}, 5]}', encoding="utf-8")
        (bruto / "controle.json").write_text("[]", encoding="utf-8")
        armazem = ArmazemVagasArquivos(tmp_path / "vagas", ["gupy"])
        assert armazem.todas_as_vagas() == []
        assert armazem.ler_controle() == {}

    def test_arquivo_aberto_no_excel(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        armazem = ArmazemVagasArquivos(tmp_path / "vagas", ["gupy"])

        def recusa(*_: object, **__: object) -> None:
            raise PermissionError("em uso")

        monkeypatch.setattr("jobfinder.infra.armazem_vagas.gravar_texto_atomico", recusa)
        with pytest.raises(ArquivoEmUso, match="aberto no Excel"):
            armazem.gravar_lista([])


def test_yaml_que_nao_e_mapa(tmp_path: Path) -> None:
    arquivo = tmp_path / "perfil.yml"
    arquivo.write_text("- a\n- b\n", encoding="utf-8")
    with pytest.raises(ValueError, match="mapa"):
        ler_yaml(arquivo)
    arquivo.write_text("", encoding="utf-8")
    assert ler_yaml(arquivo) == {}


def test_yaml_nao_executa_codigo(tmp_path: Path) -> None:
    arquivo = tmp_path / "perfil.yml"
    arquivo.write_text("x: !!python/object/apply:os.system ['echo oi']\n", encoding="utf-8")
    with pytest.raises(Exception, match="python/object"):
        ler_yaml(arquivo)
