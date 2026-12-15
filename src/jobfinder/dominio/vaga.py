"""Modelo de uma vaga encontrada por um robô de busca."""

from collections.abc import Mapping
from dataclasses import asdict, dataclass, field, fields
from typing import Any


@dataclass(slots=True)
class Vaga:
    id: str  # "<fonte>:<id na fonte>"
    fonte: str
    titulo: str
    empresa: str
    link: str
    pagina_busca: str
    cidade: str = ""
    estado: str = ""  # sigla (SP, RJ...)
    modalidade: str = ""  # remoto, hibrido, presencial ou o texto da fonte
    contrato: str = ""  # CLT, PJ, estagio... ou o texto da fonte
    nivel: str = ""
    publicada_em: str = ""  # AAAA-MM-DD
    prazo: str = ""  # AAAA-MM-DD
    pcd: bool | None = None
    descricao: str = ""
    termos: list[str] = field(default_factory=list)  # termos de busca que trouxeram a vaga
    coletada_em: str = ""  # AAAA-MM-DDTHH:MM:SS

    def para_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def de_dict(cls, dados: Mapping[str, Any]) -> "Vaga":
        """Monta a vaga a partir de um JSON gravado pelo próprio sistema, conferindo os campos."""
        nomes = {f.name for f in fields(cls)}
        obrigatorios = {"id", "fonte", "titulo", "empresa", "link", "pagina_busca"}
        faltando = obrigatorios - dados.keys()
        if faltando:
            raise ValueError(f"Vaga sem os campos: {', '.join(sorted(faltando))}")
        valores: dict[str, Any] = {}
        for nome in nomes & dados.keys():
            valor = dados[nome]
            if nome == "termos":
                valores[nome] = [str(t) for t in valor] if isinstance(valor, list) else []
            elif nome == "pcd":
                valores[nome] = valor if isinstance(valor, bool) else None
            else:
                valores[nome] = "" if valor is None else str(valor)
        return cls(**valores)
