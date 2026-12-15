"""Vagas guardadas em arquivos na pasta vagas/ (da pessoa ou de um teste).

- bruto/<fonte>.json: as vagas de cada fonte, acumuladas entre as rodadas (fonte "link" = links colados);
- bruto/controle.json: última rodada, bloqueios e fontes desligadas;
- bruto/detalhes.json: o que foi lido da página de cada vaga (ex.: descrição das vagas da 99jobs);
- candidatas.json: vagas que passaram nos filtros, para o leitor-vagas (IA);
- avaliacao/entrada/<vaga>.md: o texto de cada vaga para o leitor-vagas (gravado por `jf.py triar`);
- avaliacao/<vaga>.json: o que o leitor-vagas leu de cada vaga (gravado pela IA, conferido pelo script);
- perguntas.md: requisitos incertos agrupados, para o agente principal perguntar;
- vagas.csv: lista de vagas, abre no Excel (separador ";", UTF-8 com BOM);
- descartadas.csv: vagas descartadas e o motivo.
"""

import csv
import io
import logging
from collections.abc import Mapping, Sequence
from datetime import datetime
from pathlib import Path
from typing import Any

from jobfinder.dominio.controle import EstadoFonte
from jobfinder.dominio.erros import ArquivoEmUso
from jobfinder.dominio.lista_vagas import (
    COLUNAS,
    COLUNAS_DESCARTADAS,
    LinhaVaga,
    linha_de_csv,
    linha_para_csv,
)
from jobfinder.dominio.vaga import DetalheVaga, Vaga
from jobfinder.infra.arquivos import gravar_json, gravar_texto_atomico, ler_json

SEPARADOR = ";"
CODIFICACAO = "utf-8-sig"
log = logging.getLogger(__name__)


def _csv(cabecalho: Sequence[str], linhas: Sequence[dict[str, str]]) -> str:
    saida = io.StringIO()
    escritor = csv.DictWriter(saida, fieldnames=list(cabecalho), delimiter=SEPARADOR)
    escritor.writeheader()
    escritor.writerows(linhas)
    return saida.getvalue()


class ArmazemVagasArquivos:
    def __init__(self, pasta_vagas: Path, nomes_fontes: Sequence[str]) -> None:
        self.pasta = pasta_vagas
        self.bruto = pasta_vagas / "bruto"
        self.nomes_fontes = tuple(nomes_fontes)

    @property
    def arquivo_da_lista(self) -> Path:
        return self.pasta / "vagas.csv"

    def ler_controle(self) -> dict[str, EstadoFonte]:
        dados = ler_json(self.bruto / "controle.json")
        if not isinstance(dados, dict):
            return {}
        return {str(k): EstadoFonte.de_dict(v) for k, v in dados.items() if isinstance(v, dict)}

    def gravar_controle(self, controle: dict[str, EstadoFonte]) -> None:
        gravar_json(self.bruto / "controle.json", {k: v.para_dict() for k, v in controle.items()})

    def gravar_bruto(
        self, fonte: str, termos: Sequence[str], vagas: Sequence[Vaga], quando: datetime
    ) -> None:
        gravar_json(
            self.bruto / f"{fonte}.json",
            {
                "fonte": fonte,
                "coletada_em": quando.isoformat(timespec="seconds"),
                "termos": list(termos),
                "vagas": [v.para_dict() for v in vagas],
            },
        )

    def vagas_da_fonte(self, fonte: str) -> list[Vaga]:
        dados = ler_json(self.bruto / f"{fonte}.json")
        if not isinstance(dados, dict):
            return []
        vagas: list[Vaga] = []
        for item in dados.get("vagas") or []:
            try:
                vagas.append(Vaga.de_dict(item))
            except (ValueError, TypeError, AttributeError) as e:
                log.warning("Vaga ignorada em %s.json: %s", fonte, e)
        return vagas

    def todas_as_vagas(self) -> list[Vaga]:
        return [v for nome in self.nomes_fontes for v in self.vagas_da_fonte(nome)]

    def ler_detalhes(self) -> dict[str, DetalheVaga]:
        dados = ler_json(self.bruto / "detalhes.json")
        if not isinstance(dados, dict):
            return {}
        return {str(k): DetalheVaga.de_dict(v) for k, v in dados.items() if isinstance(v, dict)}

    def gravar_detalhes(self, detalhes: Mapping[str, DetalheVaga]) -> None:
        gravar_json(self.bruto / "detalhes.json", {k: v.para_dict() for k, v in detalhes.items()})

    def gravar_candidatas(self, vagas: Sequence[Mapping[str, Any]], quando: datetime) -> None:
        gravar_json(
            self.pasta / "candidatas.json",
            {"gerado_em": quando.isoformat(timespec="seconds"), "vagas": list(vagas)},
        )

    @property
    def pasta_de_avaliacao(self) -> Path:
        return self.pasta / "avaliacao"

    def ler_avaliacoes(self) -> dict[str, Any]:
        """Avaliações gravadas pela IA, por nome de arquivo (sem .json). JSON quebrado vira None."""
        avaliacoes: dict[str, Any] = {}
        for arquivo in sorted(self.pasta_de_avaliacao.glob("*.json")):
            try:
                avaliacoes[arquivo.stem] = ler_json(arquivo)
            except (ValueError, UnicodeDecodeError):
                avaliacoes[arquivo.stem] = None
        return avaliacoes

    def gravar_para_leitura(self, textos: Mapping[str, str]) -> None:
        """Grava avaliacao/entrada/<nome>.md e apaga as entradas que não estão mais pendentes."""
        entrada = self.pasta_de_avaliacao / "entrada"
        for antigo in entrada.glob("*.md"):
            if antigo.stem not in textos:
                antigo.unlink()
        for nome, texto in textos.items():
            gravar_texto_atomico(entrada / f"{nome}.md", texto)

    def gravar_perguntas(self, texto: str) -> None:
        gravar_texto_atomico(self.pasta / "perguntas.md", texto)

    def gravar_descartadas(self, linhas: Sequence[dict[str, str]]) -> None:
        caminho = self.pasta / "descartadas.csv"
        try:
            gravar_texto_atomico(caminho, _csv(COLUNAS_DESCARTADAS, linhas), encoding=CODIFICACAO)
        except PermissionError as e:
            raise ArquivoEmUso(f"Não consegui gravar {caminho}: o arquivo está aberto no Excel.") from e

    def ler_lista(self) -> list[LinhaVaga]:
        if not self.arquivo_da_lista.exists():
            return []
        with self.arquivo_da_lista.open(encoding=CODIFICACAO, newline="") as f:
            return [linha_de_csv(r) for r in csv.DictReader(f, delimiter=SEPARADOR)]

    def gravar_lista(self, linhas: Sequence[LinhaVaga]) -> None:
        try:
            gravar_texto_atomico(
                self.arquivo_da_lista,
                _csv(list(COLUNAS), [linha_para_csv(linha) for linha in linhas]),
                encoding=CODIFICACAO,
            )
            descartadas = self.pasta / "descartadas.csv"
            if not descartadas.exists():
                gravar_texto_atomico(descartadas, _csv(COLUNAS_DESCARTADAS, []), encoding=CODIFICACAO)
        except PermissionError as e:
            raise ArquivoEmUso(
                f"Não consegui gravar {self.arquivo_da_lista}: o arquivo está aberto no Excel. "
                "Feche e rode de novo."
            ) from e
