"""Acompanhamento das candidaturas (fase 5): quando a pessoa enviou, se a empresa respondeu, o que
está pendente e o rascunho de follow-up. Tudo por regra fixa, sem IA. Nada é enviado pelo sistema."""

from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import date
from typing import Any

from jobfinder.dominio.candidatura import empresa_tem_nome
from jobfinder.dominio.erros import EntradaInvalida
from jobfinder.dominio.filtros import EMPRESA_OCULTA
from jobfinder.dominio.texto import normalizar

DIAS_PARA_FOLLOWUP = 7  # sem resposta há mais que isso: a candidatura aparece em `pendentes`
MAXIMO_DE_LETRAS = 500


@dataclass(frozen=True, slots=True)
class Acompanhamento:
    """candidaturas/<pasta>/acompanhamento.json (gravado por `enviada`, `retorno` e `followup`)."""

    enviada_em: str = ""  # AAAA-MM-DD; vazio = a pessoa ainda não enviou
    retorno_em: str = ""
    retorno: str = ""  # o que a empresa respondeu, nas palavras da pessoa
    followup_em: str = ""  # quando o rascunho de follow-up foi gerado

    def para_dict(self) -> dict[str, str]:
        return asdict(self)


def data_valida(texto: str, campo: str) -> str:
    """Confere uma data AAAA-MM-DD (vazio passa)."""
    texto = texto.strip()
    if not texto:
        return ""
    try:
        return date.fromisoformat(texto).isoformat()
    except ValueError as e:
        raise EntradaInvalida(f"'{campo}' deve ser uma data no formato AAAA-MM-DD (veio {texto!r}).") from e


def ler_acompanhamento(dados: object, origem: str) -> Acompanhamento:
    """Confere o acompanhamento.json. Arquivo ausente (None) = nada registrado ainda."""
    if dados is None:
        return Acompanhamento()
    if not isinstance(dados, Mapping):
        raise EntradaInvalida(f"{origem}: o arquivo deve ter um objeto JSON.")
    campos: dict[str, str] = {}
    for campo in ("enviada_em", "retorno_em", "retorno", "followup_em"):
        valor = dados.get(campo, "")
        if not isinstance(valor, str):
            raise EntradaInvalida(f"{origem}: '{campo}' deve ser texto.")
        campos[campo] = " ".join(valor.split())[:MAXIMO_DE_LETRAS]
    for campo in ("enviada_em", "retorno_em", "followup_em"):
        campos[campo] = data_valida(campos[campo], f"{origem}: {campo}")
    return Acompanhamento(**campos)


@dataclass(frozen=True, slots=True)
class Candidatura:
    """O que o acompanhamento mostra de uma candidatura."""

    codigo: str
    pasta: str
    empresa: str
    cargo: str  # cargo curto (o mesmo que o redator cita na mensagem)
    nota: str
    link: str
    acompanhamento: Acompanhamento

    def dias_sem_resposta(self, hoje: date) -> int | None:
        """Dias desde o envio, se foi enviada e a empresa ainda não respondeu."""
        a = self.acompanhamento
        if not a.enviada_em or a.retorno_em:
            return None
        return (hoje - date.fromisoformat(a.enviada_em)).days

    def status(self, hoje: date, dias: int = DIAS_PARA_FOLLOWUP) -> str:
        a = self.acompanhamento
        if a.retorno_em:
            return f"respondida em {a.retorno_em}"
        if not a.enviada_em:
            return "preparada, falta enviar"
        espera = self.dias_sem_resposta(hoje) or 0
        if espera > dias:
            return f"sem resposta há {espera} dias"
        return f"enviada em {a.enviada_em}"

    def proximo_passo(self, hoje: date, dias: int = DIAS_PARA_FOLLOWUP) -> str:
        a = self.acompanhamento
        if a.retorno_em:
            return "ver a resposta da empresa"
        if not a.enviada_em:
            return f"revisar e enviar; depois: python jf.py enviada {self.codigo}"
        if (self.dias_sem_resposta(hoje) or 0) > dias:
            if a.followup_em:
                return f"follow-up gerado em {a.followup_em}: enviar (se ainda não enviou)"
            return f"python jf.py followup {self.codigo}"
        return "esperar a resposta"


def pendentes(
    candidaturas: Sequence[Candidatura], hoje: date, dias: int = DIAS_PARA_FOLLOWUP
) -> list[Candidatura]:
    """Enviadas, sem resposta há mais de ``dias`` dias, as mais antigas primeiro."""
    atrasadas = [c for c in candidaturas if (c.dias_sem_resposta(hoje) or 0) > dias]
    return sorted(atrasadas, key=lambda c: c.acompanhamento.enviada_em)


def _celula(texto: str) -> str:
    return " ".join(texto.replace("|", "/").split()) or "-"


def texto_do_acompanhamento(
    nome: str, candidaturas: Sequence[Candidatura], hoje: date, dias: int = DIAS_PARA_FOLLOWUP
) -> str:
    """acompanhamento.md: uma linha por candidatura (refeito pelo `jf.py pendentes`)."""
    linhas = [
        f"# Acompanhamento das candidaturas: {nome}",
        "",
        f"Gerado por `python jf.py pendentes` em {hoje.isoformat()}. Os dados ficam em "
        "`candidaturas/<pasta>/acompanhamento.json` (comandos `enviada`, `retorno` e `followup`).",
        "",
        "| Enviada em | Empresa | Cargo | Nota | Status | Próximo passo |",
        "|---|---|---|---|---|---|",
    ]
    ordem = sorted(candidaturas, key=lambda c: (c.acompanhamento.enviada_em or "9999", c.empresa.lower()))
    linhas += [
        "| "
        + " | ".join(
            _celula(x)
            for x in (
                c.acompanhamento.enviada_em,
                c.empresa,
                c.cargo,
                c.nota,
                c.status(hoje, dias),
                c.proximo_passo(hoje, dias),
            )
        )
        + " |"
        for c in ordem
    ]
    return "\n".join(linhas) + "\n"


def texto_do_followup(candidatura: Candidatura, perfil: Mapping[str, Any]) -> str:
    """Rascunho de follow-up a partir de um modelo fixo, só com dados que já existem: nome e contato
    do perfil, empresa, cargo e data do envio. A pessoa revisa e envia; o sistema nunca envia."""
    nome = str(perfil.get("nome") or "").strip()
    contato = perfil.get("contato") if isinstance(perfil.get("contato"), Mapping) else {}
    meios = [str(contato.get(c) or "").strip() for c in ("email", "telefone")] if contato else []
    empresa = candidatura.empresa
    tem_nome = empresa_tem_nome(empresa) and not any(p in normalizar(empresa) for p in EMPRESA_OCULTA)
    na_empresa = f" na empresa {empresa}" if tem_nome else ""
    data = date.fromisoformat(candidatura.acompanhamento.enviada_em).strftime("%d/%m/%Y")
    assinatura = [nome, *(m for m in meios if m)]
    return "\n".join(
        [
            f"Assunto: Acompanhamento da candidatura para {candidatura.cargo}",
            "",
            "Olá, tudo bem?",
            "",
            f"Enviei minha candidatura para a vaga de {candidatura.cargo}{na_empresa} no dia {data} e "
            "gostaria de saber se há novidades sobre o processo seletivo.",
            "",
            "Continuo com interesse na vaga e à disposição para enviar qualquer informação ou conversar.",
            "",
            "Agradeço a atenção.",
            "",
            *assinatura,
            "",
        ]
    )
