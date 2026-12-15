"""Controle das rodadas de busca: uma vez por dia, parar quando bloqueado, desligar quando proibido."""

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


def motivo_para_pular(estado: EstadoFonte, hoje: date, *, limite_diario: bool = True) -> str | None:
    """Se a fonte não deve rodar agora, devolve o motivo em linguagem simples.

    ``limite_diario=False`` só tira a regra de uma rodada por dia (uso durante o desenvolvimento).
    Fonte desligada pelo robots.txt ou bloqueada hoje continua sem rodar."""
    dia = hoje.isoformat()
    if estado.desligada:
        return f"desligada desde {estado.desligada}: {estado.motivo}"
    if limite_diario and estado.ultima_rodada == dia:
        return "já rodou hoje (limite de uma vez por dia)"
    if estado.bloqueada_em == dia:
        return f"bloqueada hoje: {estado.motivo}"
    return None
