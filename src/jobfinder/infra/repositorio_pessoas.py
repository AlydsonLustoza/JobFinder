"""Pessoas guardadas em pastas: pessoas/<id>/ e a pessoa ativa em .pessoa-ativa."""

from datetime import date
from pathlib import Path
from typing import Any

import yaml

from jobfinder.dominio.erros import EntradaInvalida, PessoaNaoEncontrada
from jobfinder.dominio.pessoa import Pessoa
from jobfinder.infra.arquivos import gravar_texto_atomico, gravar_yaml, ler_yaml

EXTENSOES_CV = frozenset({".pdf", ".docx", ".md", ".txt"})
# Arquivos que o próprio sistema grava em entrada/: nunca contam como o currículo da pessoa.
ARQUIVOS_GERADOS = frozenset(
    {"analise.md", "respostas.md", "curriculo.txt", "formulario.md", "conferencia-base.md"}
)
SUBPASTAS = ("entrada", "vagas/bruto", "candidaturas")


class RepositorioPessoasArquivos:
    def __init__(self, raiz: Path) -> None:
        self.raiz = raiz
        self.pasta_pessoas = raiz / "pessoas"
        self.arquivo_ativa = raiz / ".pessoa-ativa"

    def _pasta(self, pid: str) -> Path:
        pasta = (self.pasta_pessoas / pid).resolve()
        # Defesa contra ids como "../x": a pasta tem de ficar dentro de pessoas/.
        if pasta.parent != self.pasta_pessoas.resolve():
            raise PessoaNaoEncontrada(f"Id inválido: {pid!r}.")
        return pasta

    def ids(self) -> set[str]:
        if not self.pasta_pessoas.is_dir():
            return set()
        return {p.name for p in self.pasta_pessoas.iterdir() if p.is_dir()}

    def criar(self, pid: str, nome: str, hoje: date) -> Pessoa:
        pasta = self._pasta(pid)
        for sub in SUBPASTAS:
            (pasta / sub).mkdir(parents=True, exist_ok=True)
        gravar_yaml(pasta / "info.yml", {"nome": nome, "criado_em": hoje.isoformat()})
        gravar_texto_atomico(
            pasta / "acompanhamento.md",
            f"# Acompanhamento das candidaturas: {nome}\n\n"
            "| Data | Empresa | Cargo | Nota | Status | Próximo passo |\n|---|---|---|---|---|---|\n",
        )
        return Pessoa(pid, nome, pasta)

    def carregar(self, pid: str) -> Pessoa:
        pasta = self._pasta(pid)
        if not pasta.is_dir():
            raise PessoaNaoEncontrada(f"Pessoa não encontrada: {pid}.")
        perfil = ler_yaml(pasta / "perfil.yml") or {}
        info = ler_yaml(pasta / "info.yml") or {}
        nome = str(perfil.get("nome") or info.get("nome") or pid)
        return Pessoa(pid, nome, pasta)

    def id_ativo(self) -> str | None:
        if not self.arquivo_ativa.exists():
            return None
        return self.arquivo_ativa.read_text(encoding="utf-8").strip() or None

    def definir_ativa(self, pid: str) -> None:
        gravar_texto_atomico(self.arquivo_ativa, pid)

    def ler_perfil(self, pessoa: Pessoa) -> dict[str, Any] | None:
        return ler_yaml(pessoa.pasta / "perfil.yml")

    def curriculos(self, pessoa: Pessoa) -> list[Path]:
        entrada = pessoa.pasta / "entrada"
        if not entrada.is_dir():
            return []
        return sorted(
            p
            for p in entrada.iterdir()
            if p.is_file() and p.suffix.lower() in EXTENSOES_CV and p.name not in ARQUIVOS_GERADOS
        )

    def existe(self, pessoa: Pessoa, relativo: str) -> bool:
        return self._arquivo(pessoa, relativo).exists()

    def _arquivo(self, pessoa: Pessoa, relativo: str) -> Path:
        pasta = pessoa.pasta.resolve()
        caminho = (pasta / relativo).resolve()
        # Defesa: nenhum caminho pode sair da pasta da própria pessoa.
        if pasta not in caminho.parents:
            raise EntradaInvalida(f"Caminho fora da pasta da pessoa: {relativo!r}.")
        return caminho

    def ler_texto(self, pessoa: Pessoa, relativo: str) -> str | None:
        caminho = self._arquivo(pessoa, relativo)
        return caminho.read_text(encoding="utf-8-sig") if caminho.exists() else None

    def gravar_texto(self, pessoa: Pessoa, relativo: str, texto: str) -> None:
        gravar_texto_atomico(self._arquivo(pessoa, relativo), texto)

    def ler_yaml(self, pessoa: Pessoa, relativo: str) -> dict[str, Any] | None:
        try:
            return ler_yaml(self._arquivo(pessoa, relativo))
        except (ValueError, yaml.YAMLError) as e:
            raise EntradaInvalida(f"O arquivo {relativo} está com o formato errado: {e}") from e

    def gravar_perfil(self, pessoa: Pessoa, perfil: dict[str, Any]) -> None:
        gravar_yaml(self._arquivo(pessoa, "perfil.yml"), perfil)

    def pastas(self, pessoa: Pessoa, relativo: str) -> list[str]:
        pasta = self._arquivo(pessoa, relativo)
        return sorted(p.name for p in pasta.iterdir() if p.is_dir()) if pasta.is_dir() else []

    def caminho(self, pessoa: Pessoa, relativo: str) -> Path:
        return self._arquivo(pessoa, relativo)
