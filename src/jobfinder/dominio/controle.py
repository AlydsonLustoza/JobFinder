"""Controle das rodadas de busca: parar quando bloqueado, desligar quando proibido.

Não há limite de rodadas por dia (decisão do usuário em 2026-12-17); ``ultima_rodada`` só registra."""

from collections.abc import Mapping
from dataclasses import asdict, dataclass
from datetime import date
from typing import Any


@dataclass(slots=True)
class EstadoFonte:
    ultima_rodada: str = ""  # AAAA-MM-DD
    bloqueada_em: str = ""
    desligada: str = ""
    motivo: str = ""

    def para_dict(self) -> dict[str, str]:
        return {k: v for k, v in asdict(self).items() if v}

    @classmethod
    def de_dict(cls, dados: Mapping[str, Any]) -> "EstadoFonte":
        return cls(
            **{k: str(dados.get(k) or "") for k in ("ultima_rodada", "bloqueada_em", "desligada", "motivo")}
        )


def motivo_para_pular(estado: EstadoFonte, hoje: date) -> str | None:
    """Se a fonte não deve rodar agora (desligada pelo robots.txt ou bloqueada hoje), devolve o
    motivo em linguagem simples."""
    dia = hoje.isoformat()
    if estado.desligada:
        return f"desligada desde {estado.desligada}: {estado.motivo}"
    if estado.bloqueada_em == dia:
        return f"bloqueada hoje: {estado.motivo}"
    return None
