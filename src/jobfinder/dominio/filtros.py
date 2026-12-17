"""Filtros objetivos das vagas (seção 9 do plano), aplicados por script, sem IA.

Cada vaga recebe:
- motivos de descarte: a vaga sai da lista e vai para descartadas.csv com o motivo;
- alertas: a vaga fica na lista com o status "verificar", para a pessoa conferir.

Regra de ouro: só descarta quando a informação é certa (campo próprio da fonte ou frase
inequívoca). Na dúvida, vira alerta. Requisitos do texto livre ficam para o leitor-vagas (IA).
"""

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any, Literal
from urllib.parse import urlsplit

from jobfinder.dominio.estagio import alerta_de_semestre, estudo_do_perfil, motivo_de_descarte
from jobfinder.dominio.municipios import SEM_MUNICIPIOS, Municipios, local_no_titulo, municipios_no_titulo
from jobfinder.dominio.perfil import MODALIDADES, NIVEIS, REGIMES
from jobfinder.dominio.texto import (
    ESTADOS,
    formatar_reais,
    lista_de_textos,
    nome_do_estado,
    normalizar,
    tem_frase,
    uf,
)
from jobfinder.dominio.vaga import Vaga

DIAS_MAXIMOS = 30
# Contratos que a fonte informa com outro nome: para qual tipo do perfil eles contam.
CONTRATO_EQUIVALENTE: dict[str, str] = {"cooperado": "autonomo", "estagio_de_ferias": "estagio"}
CONTRATO_INCERTO: dict[str, str] = {
    "banco_de_talentos": "banco de talentos (cadastro para vagas futuras, não uma vaga aberta agora)",
    "trainee": "trainee (programa para quem se formou há pouco; confira o tipo de contrato)",
    "professor": "vaga de professor (confira o tipo de contrato)",
}
# Frases inequívocas de golpe: a vaga é descartada.
GOLPE: tuple[str, ...] = (
    "taxa de inscricao", "taxa de adesao", "taxa de cadastro", "pagar uma taxa", "pagamento de taxa",
    "investimento inicial", "pagar pelo kit", "pagar o kit", "curso pago obrigatorio",
    "ganhos faceis", "dinheiro facil", "renda garantida", "ganho garantido",
)  # fmt: skip
# Sinais fracos: a vaga fica, mas com alerta.
SUSPEITO: tuple[str, ...] = (
    "dados bancarios", "numero do cartao", "senha do banco", "somente pelo whatsapp",
    "apenas pelo whatsapp", "chame no whatsapp", "chamar no whatsapp", "envie mensagem no whatsapp",
    # "kit" também aparece em benefício ("ajuda na compra do kit escolar"): só alerta.
    "comprar o kit", "kit inicial",
)  # fmt: skip
SO_COMISSAO: tuple[str, ...] = (
    "somente comissao", "apenas comissao", "so comissao", "100% comissionad", "exclusivamente comissionad",
    "ganhos por comissao", "remuneracao por comissao",
)  # fmt: skip
PCD: tuple[str, ...] = (
    "pcd", "pessoa com deficiencia", "pessoas com deficiencia", "profissionais com deficiencia",
)  # fmt: skip
# Vaga só para PcD (decisão do usuário, 2026-12-16; 2026-12-17): sai para quem não disse que é PcD.
_EXCLUSIVA_PCD = re.compile(
    r"\bexclusiv[ao]s?(?: (?:para|a|aos|as))? "
    r"(?:pcds?\b|(?:profissionais|pessoas|candidat[oa]s) com deficiencia)"
    r"|\b(?:pcds?|deficiencia) exclusiv"
)
# A frase vai até o fim da sentença; o ponto do milhar ("1.800") não encerra a frase.
_SALARIO = re.compile(r"(?:salario|remuneracao|bolsa)(?:[^.;\n]|\.(?=\d)){0,60}")
_REAIS = re.compile(r"r\$\s*(\d{1,3}(?:\.\d{3})+|\d+)(?:,\d{2})?")
# Valor por hora, dia, semana ou ano vira valor por mês (ideia do JobSpy, que guarda o intervalo do
# salário). Mês de trabalho: 220 horas, 22 dias, 4,3 semanas. O período vem logo depois do valor.
_PERIODO = re.compile(
    r"\s*(?:brutos?|liquidos?|reais)?\s*(?:por |/ ?|ao |a )?"
    r"(hora\b|h\b|dia\b|diaria|semana|semanal|ano\b|anual|mes\b|mensal)"
)
# Valor por dia ou por hora perto de um benefício ("vale-transporte de R$ 20 por dia") não é salário:
# é ignorado (o filtro só descarta com certeza).
_BENEFICIO_PERTO = re.compile(
    r"\b(?:vales?|vt|vr|va|auxilio|ajuda|beneficios?|alimentacao|refeicao|transporte|combustivel)\b"
)
_POR_MES = {
    "hora": 220.0, "h": 220.0, "dia": 22.0, "diaria": 22.0, "semana": 4.3, "semanal": 4.3,
    "ano": 1 / 12, "anual": 1 / 12, "mes": 1.0, "mensal": 1.0,
}  # fmt: skip


@dataclass(frozen=True, slots=True)
class Criterios:
    """O que o perfil da pessoa diz, já conferido e normalizado para os filtros."""

    regimes: frozenset[str]
    modalidades: frozenset[str]
    cidades: frozenset[tuple[str, str]]  # (cidade normalizada, UF ou "" se a pessoa não disse)
    cargos_descartados: tuple[str, ...]  # normalizados
    palavras_eliminatorias: tuple[str, ...]  # normalizadas
    salario_minimo: float | None
    municipios: Municipios = field(default_factory=dict)  # lista do IBGE, para achar a cidade no título
    pcd: bool | None = None  # a pessoa é PcD? None = não informou
    niveis: frozenset[str] = frozenset()  # níveis aceitos (vazio = não informou)
    vagas_afirmativas: bool = False  # a pessoa pediu só vagas abertas a PcD
    estudo: str = ""  # nível de estágio que a pessoa pode fazer: medio, tecnico, superior ou ""


_COM_UF = re.compile(r"^(.*?)\s*(?:[-/,(]\s*)([a-z]{2})\)?$")


def _uf_de_casa(perfil: Mapping[str, Any]) -> str:
    local = perfil.get("localizacao")
    estado = local.get("estado") if isinstance(local, Mapping) else None
    sigla = uf(estado if isinstance(estado, str) else "")
    return sigla if sigla in SIGLAS else ""


def _cidade_aceita(texto: str, uf_padrao: str) -> tuple[str, str]:
    """'Osasco' -> ('osasco', UF onde a pessoa mora); 'Juazeiro-BA' -> ('juazeiro', 'BA')."""
    nome = normalizar(texto)
    if (m := _COM_UF.match(nome)) and m.group(2).upper() in SIGLAS:
        return m.group(1), m.group(2).upper()
    return nome, uf_padrao


def criterios_de(perfil: Mapping[str, Any], municipios: Municipios = SEM_MUNICIPIOS) -> Criterios:
    pref = perfil.get("preferencias")
    pref = pref if isinstance(pref, Mapping) else {}
    salario = perfil.get("salario_minimo")
    return Criterios(
        regimes=frozenset(r for r in lista_de_textos(pref.get("regimes_aceitos")) if r in REGIMES),
        modalidades=frozenset(
            m for m in lista_de_textos(pref.get("modalidades_aceitas")) if m in MODALIDADES
        ),
        cidades=frozenset(
            _cidade_aceita(c, _uf_de_casa(perfil)) for c in lista_de_textos(pref.get("cidades_aceitas"))
        ),
        cargos_descartados=tuple(normalizar(c) for c in lista_de_textos(perfil.get("cargos_descartados"))),
        palavras_eliminatorias=tuple(
            normalizar(p) for p in lista_de_textos(perfil.get("palavras_eliminatorias"))
        ),
        salario_minimo=float(salario)
        if isinstance(salario, int | float) and not isinstance(salario, bool)
        else None,
        municipios=municipios,
        pcd=pcd if isinstance(pcd := perfil.get("pcd"), bool) else None,
        niveis=frozenset(n for n in lista_de_textos(pref.get("niveis")) if n in NIVEIS),
        vagas_afirmativas=perfil.get("vagas_afirmativas") is True,
        estudo=estudo_do_perfil(perfil),
    )


@dataclass(frozen=True, slots=True)
class Avaliacao:
    vaga: Vaga
    descarte: tuple[str, ...] = ()
    alertas: tuple[str, ...] = ()

    @property
    def situacao(self) -> Literal["descartada", "verificar", "candidata"]:
        if self.descarte:
            return "descartada"
        return "verificar" if self.alertas else "candidata"


def _achar(frases: Iterable[str], texto: str) -> str | None:
    return next((f for f in frases if tem_frase(f, texto)), None)


def salario_informado(vaga: Vaga) -> float | None:
    """Maior valor em reais do campo de salário ou de uma frase "salário ... R$ X" da descrição."""
    trechos = [normalizar(vaga.salario)] if vaga.salario else []
    trechos += [m.group(0) for m in _SALARIO.finditer(normalizar(vaga.descricao))]
    valores: list[float] = []
    for trecho in trechos:
        for m in _REAIS.finditer(trecho):
            valor = float(m.group(1).replace(".", ""))
            periodo = _PERIODO.match(trecho, m.end())
            if periodo:  # "R$ 25 por hora" -> R$ 5.500 por mês
                perto = trecho[max(0, m.start() - 25) : periodo.end() + 20]
                if not _BENEFICIO_PERTO.search(perto):
                    valores.append(round(valor * _POR_MES[periodo.group(1)], 2))
            elif valor >= 100:  # "R$ 30 de vale" não é salário
                valores.append(valor)
    return max(valores) if valores else None


# ---- lugar e modalidade escritos no título ou na descrição ---------------------------------------------

SIGLAS = frozenset(ESTADOS.values())
# Vaga confidencial (no nome da empresa ou no título) é descartada (decisão do usuário em 2026-12-15).
CONFIDENCIAL: tuple[str, ...] = (
    "confidencial",
    "confidenciais",
    "sigiloso",
    "sigilosa",
    "sigilosos",
    "sigilosas",
)
# No nome da empresa, também quando vem colado (ex.: "vagasconfidenciaise").
_RAIZ_CONFIDENCIAL: tuple[str, ...] = ("confidencia", "sigilos")
EMPRESA_OCULTA: tuple[str, ...] = ("nao divulgado", "nao divulgada", "nao informado", "nao informada")
_MODO = r"(presencial|hibrid[oa]|remot[oa]|home[ -]office|teletrabalho)"
_MODO_NO_TEXTO = (
    re.compile(
        # "forma" só com "de trabalho": "suporte de forma remota ou presencial" é tarefa, não modalidade
        r"\b(?:(?:modelo|regime|modalidade|formato)(?: de (?:trabalho|atuacao|contratacao))?"
        r"|forma de (?:trabalho|atuacao))"
        rf"\s*:?\s*{_MODO}"
    ),
    re.compile(
        rf"\b(?:trabalh(?:o|ar|am|amos)|atuacao|vaga|posicao|estagio|jornada)(?: 100%)?(?: em)? {_MODO}"
    ),
    re.compile(rf"\b100% {_MODO}"),
)
_MODO_NO_TITULO = re.compile(rf"\b{_MODO}\b")
# Vaga "remota" que pede presença de vez em quando não é 100% remota (decisão do usuário, 2026-12-16):
# conta como híbrida. Ex.: técnico de campo, carro próprio, "ida presencial conforme a necessidade".
_IDA_PRESENCIAL = re.compile(
    r"\b(?:idas? presencia(?:l|is)|comparecimento presencial|presenca fisica"
    r"|suporte (?:remoto e |tecnico )?presencial|(?:atendimento|suporte) (?:remoto|online) e presencial"
    r"|(?:carro|veiculo|automovel|moto) propri[oa]"
    r"|tecnic[oa] de campo|field service|trabalho de campo|atuacao em campo|atendimento em campo"
    r"|visitas? (?:tecnicas?|a clientes|aos clientes|externas?|presencia(?:l|is))"
    r"|disponibilidade para (?:deslocamentos?|viagens?|viajar))\b"
)
_LETRAS = r"[^\W\d_]+"
_UFS = "|".join(sorted(s.lower() for s in SIGLAS))
# "Santos/SP", "São Paulo / SP" (título e descrição) e "| Campos do Jordão - SP" (só no título).
_CIDADE_BARRA = re.compile(rf"({_LETRAS}(?: {_LETRAS}){{0,6}})\s*/\s*({_UFS})(?![^\W\d_])")
_CIDADE_HIFEN = re.compile(rf"[|(\-–,.]\s*({_LETRAS}(?: {_LETRAS}){{0,6}})\s+[-–]\s+({_UFS})(?![^\W\d_])")
# Palavras que vêm antes do nome da cidade ("trabalho em São Paulo/SP"): o nome começa depois delas.
_ANTES_DA_CIDADE = frozenset({
    "em", "no", "na", "para", "local", "cidade", "unidade", "sede", "e", "ou",
    "agencia", "ag", "filial", "loja", "bairro", "regiao", "polo",
})  # fmt: skip
_LIGACOES = frozenset({"de", "da", "do", "dos", "das"})
MAXIMO_DE_PALAVRAS_NA_CIDADE = 4


def _modo(palavra: str) -> str:
    return (
        "hibrido" if palavra.startswith("hibrid") else "presencial" if palavra == "presencial" else "remoto"
    )


def modalidades_no_texto(vaga: Vaga) -> set[str]:
    """Modalidades escritas na vaga: qualquer menção no título; na descrição, só frases claras
    ("modelo de trabalho: híbrido", "trabalho presencial", "100% remoto")."""
    achadas = {_modo(m.group(1)) for m in _MODO_NO_TITULO.finditer(normalizar(vaga.titulo))}
    descricao = normalizar(vaga.descricao)
    return achadas | {_modo(m.group(1)) for padrao in _MODO_NO_TEXTO for m in padrao.finditer(descricao)}


def ida_presencial(vaga: Vaga) -> str:
    """Trecho que mostra que a vaga pede presença (ex.: "carro proprio"), ou "" se não pede."""
    achado = _IDA_PRESENCIAL.search(normalizar(f"{vaga.titulo} {vaga.descricao}"))
    return achado.group() if achado else ""


def _nome_da_cidade(trecho: str) -> str:
    palavras = trecho.split()
    ultimo_marcador = max(
        (i for i, p in enumerate(palavras) if normalizar(p) in _ANTES_DA_CIDADE), default=-1
    )
    palavras = palavras[ultimo_marcador + 1 :]
    while palavras and normalizar(palavras[0]) in _LIGACOES:  # "agência de Mercedes" -> "Mercedes"
        palavras = palavras[1:]
    if palavras and palavras[-1].upper() in SIGLAS:  # "Sicredi Fronteiras PR/SC": não é cidade
        return ""
    return " ".join(palavras) if 0 < len(palavras) <= MAXIMO_DE_PALAVRAS_NA_CIDADE else ""


def cidades_no_texto(vaga: Vaga) -> list[tuple[str, str]]:
    """Cidades escritas como "Cidade/UF" no título ou na descrição, ou "| Cidade - UF" no título.
    Devolve [(cidade normalizada, UF)], sem repetir."""
    titulo = " ".join(vaga.titulo.lower().split())
    descricao = " ".join(vaga.descricao.lower().split())
    achados = [
        *_CIDADE_HIFEN.finditer(titulo),
        *_CIDADE_BARRA.finditer(titulo),
        *_CIDADE_BARRA.finditer(descricao),
    ]
    cidades: list[tuple[str, str]] = []
    for m in achados:
        nome = normalizar(_nome_da_cidade(m.group(1)))
        if nome and (nome, m.group(2).upper()) not in cidades:
            cidades.append((nome, m.group(2).upper()))
    return cidades


def _lugar(lugar: tuple[str, str]) -> str:
    cidade, sigla = lugar
    nome = " ".join(p if p in {"de", "do", "da", "dos", "das"} else p.capitalize() for p in cidade.split())
    return f"{nome}-{sigla}" if sigla else nome


@dataclass(slots=True)
class _Juiz:
    vaga: Vaga
    criterios: Criterios
    hoje: date
    descarte: list[str] = field(default_factory=list)
    alertas: list[str] = field(default_factory=list)

    @property
    def titulo(self) -> str:
        return normalizar(self.vaga.titulo)

    @property
    def texto(self) -> str:
        return normalizar(f"{self.vaga.titulo} {self.vaga.descricao}")

    def datas(self) -> None:
        hoje = self.hoje.isoformat()
        if self.vaga.prazo and self.vaga.prazo < hoje:
            self.descarte.append(f"inscrições encerradas em {self.vaga.prazo}")
        limite = (self.hoje - timedelta(days=DIAS_MAXIMOS)).isoformat()
        if self.vaga.publicada_em and self.vaga.publicada_em < limite:
            self.descarte.append(f"publicada há mais de {DIAS_MAXIMOS} dias ({self.vaga.publicada_em})")

    def palavras(self) -> None:
        if cargo := _achar(self.criterios.cargos_descartados, self.titulo):
            self.descarte.append(f"cargo que a pessoa não quer: '{cargo}'")
        if palavra := _achar(self.criterios.palavras_eliminatorias, self.texto):
            self.descarte.append(f"tem a palavra eliminatória '{palavra}'")
        if golpe := _achar(GOLPE, self.texto):
            self.descarte.append(f"sinal de golpe: '{golpe}'")
        if suspeito := _achar(SUSPEITO, self.texto):
            self.alertas.append(f"sinal suspeito: '{suspeito}' (confira a empresa antes de mandar dados)")
        if _EXCLUSIVA_PCD.search(self.texto):
            # só passa para quem disse que é PcD (decisão do usuário, 2026-12-17: sem dizer = não é)
            if self.criterios.pcd is False:
                self.descarte.append("vaga exclusiva para PcD (pessoa com deficiência), e a pessoa não é PcD")
            elif self.criterios.pcd is None:
                self.descarte.append(
                    "vaga exclusiva para PcD (pessoa com deficiência), e o perfil não diz que a pessoa é PcD"
                )
        elif _achar(PCD, self.titulo):
            self.alertas.append("vaga afirmativa ou exclusiva para PcD (pessoa com deficiência): confira")
        # a pessoa pediu só vagas afirmativas: sai a vaga que a fonte diz não ser aberta a PcD (Gupy)
        if self.criterios.vagas_afirmativas and self.vaga.pcd is False:
            self.descarte.append("vaga não aberta a PcD, e a pessoa pediu só vagas afirmativas")

    def salario(self) -> None:
        minimo, valor = self.criterios.salario_minimo, salario_informado(self.vaga)
        if minimo is not None and valor is not None and valor < minimo:
            self.descarte.append(
                f"salário informado ({formatar_reais(valor)}) abaixo do mínimo ({formatar_reais(minimo)})"
            )

    def contrato(self) -> None:
        bruto = self.vaga.contrato
        if _achar(SO_COMISSAO, self.texto) and bruto in {"", "CLT"}:
            bruto = "autonomo"  # vaga só comissionada conta como autônomo (seção 9)
        tipo = CONTRATO_EQUIVALENTE.get(bruto, bruto)
        if tipo in REGIMES and self.criterios.regimes and tipo not in self.criterios.regimes:
            aceitos = ", ".join(sorted(self.criterios.regimes))
            self.descarte.append(f"contrato {tipo} fora dos aceitos ({aceitos})")
        elif tipo in CONTRATO_INCERTO:
            self.alertas.append(CONTRATO_INCERTO[tipo])
        elif tipo and tipo not in REGIMES:
            self.alertas.append(f"tipo de contrato não reconhecido: '{tipo}'")

    def estagio(self) -> None:
        if motivo := motivo_de_descarte(self.vaga, self.criterios.estudo):
            self.descarte.append(motivo)
        if alerta := alerta_de_semestre(self.vaga):
            self.alertas.append(alerta)

    def empresa(self) -> None:
        nome = normalizar(self.vaga.empresa)
        # a página da empresa na Gupy também denuncia (ex.: vagasconfidenciais.gupy.io; ideia do career-ops)
        subdominio = (urlsplit(self.vaga.link).hostname or "").split(".")[0]
        if any(r in nome for r in _RAIZ_CONFIDENCIAL):
            self.descarte.append(f"empresa confidencial ('{self.vaga.empresa}')")
        elif any(r in normalizar(subdominio) for r in _RAIZ_CONFIDENCIAL):
            self.descarte.append(f"empresa confidencial (no endereço da vaga: {subdominio})")
        elif _achar(CONFIDENCIAL, normalizar(self.vaga.titulo)):
            self.descarte.append("vaga confidencial (no título)")
        elif not nome:
            self.alertas.append("empresa não informada: confira quem contrata antes de mandar dados")
        elif _achar(EMPRESA_OCULTA, nome):
            self.alertas.append(
                f"empresa não identificada ('{self.vaga.empresa}'): "
                "confira quem contrata antes de mandar dados"
            )

    def lugar(self) -> None:
        campo = self.vaga.modalidade if self.vaga.modalidade in MODALIDADES else ""
        no_texto = modalidades_no_texto(self.vaga)
        if campo and (outras := no_texto - {campo}):
            self.alertas.append(
                f"o campo diz {campo}, mas o texto fala em {', '.join(sorted(outras))}: confira"
            )
        modos = no_texto | ({campo} if campo else set())
        if not modos:
            self.alertas.append("modalidade não informada (remoto, híbrido ou presencial?)")
            return
        presenca = ida_presencial(self.vaga) if "remoto" in modos else ""
        if presenca:
            modos = (modos - {"remoto"}) | {"hibrido"}
        aceitas = self.criterios.modalidades
        possiveis = modos & aceitas if aceitas else modos
        if not possiveis:
            motivo = f' (pede presença: "{presenca}"; não é 100% remota)' if presenca else ""
            self.descarte.append(
                f"modalidade {'/'.join(sorted(modos))} fora das aceitas ({', '.join(sorted(aceitas))})"
                + motivo
            )
            return
        if presenca:
            self.alertas.append(f'diz remoto, mas pede presença ("{presenca}"): conta como híbrida')
        if "remoto" in possiveis:
            return  # pode ser remota (se houver dúvida, o alerta acima já avisa): a cidade não decide
        self.cidade("/".join(sorted(possiveis - {"remoto"})))

    def cidade(self, modo: str) -> None:
        campo = (normalizar(self.vaga.cidade), uf(self.vaga.estado)) if self.vaga.cidade.strip() else None
        escritas, do_titulo = self._cidades_escritas()
        if campo is None and do_titulo:
            # Sem cidade no campo, mas o título diz uma cidade que existe (lista do IBGE): vale como o campo.
            campo, escritas = do_titulo[0], [*do_titulo[1:], *escritas]
        no_texto = [c for c in escritas if campo is None or c[0] != campo[0]]
        onde = (
            "-".join(x for x in (self.vaga.cidade.strip(), uf(self.vaga.estado)) if x)
            if self.vaga.cidade.strip()
            else f"{_lugar(campo)} (pelo título)"
            if campo
            else ""
        )
        if campo and no_texto and any(self._aceita(c) != self._aceita(campo) for c in no_texto):
            # só avisa quando a dúvida muda a decisão (uma cidade é aceita e a outra não)
            self.alertas.append(
                f"o campo diz {onde}, mas o texto fala em {', '.join(map(_lugar, no_texto))}: confira"
            )
        if campo is None and not no_texto:
            local = local_no_titulo(self.vaga.titulo)
            dica = f" (o título fala em '{local}': confira onde fica)" if local else ""
            self.alertas.append(f"vaga {modo} sem cidade informada{dica}")
        elif not self.criterios.cidades:
            self.alertas.append(f"vaga {modo}: o perfil não tem cidades aceitas")
        elif not any(map(self._aceita, [*([campo] if campo else []), *no_texto])):
            if campo is not None:
                self.descarte.append(f"vaga {modo} em {onde}, fora das cidades aceitas")
            else:  # cidade só no texto: pode ter sido lida errado, então só avisa
                lugares = ", ".join(map(_lugar, no_texto))
                self.alertas.append(
                    f"o texto diz que a vaga é em {lugares}, fora das cidades aceitas: confira"
                )

    def _cidades_escritas(self) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
        """Cidades escritas na vaga: (todas, só as do título confirmadas pela lista do IBGE).
        Com a lista, só vale cidade que existe; nome que existe em vários estados, sem UF, é ignorado."""
        lista = self.criterios.municipios
        escritas = [
            c for c in cidades_no_texto(self.vaga) if not lista or c[1] in lista.get(c[0], frozenset())
        ]
        do_titulo = [c for c in municipios_no_titulo(self.vaga.titulo, lista) if c[1]]
        cidade_do_campo = normalizar(self.vaga.cidade)
        if cidade_do_campo and tem_frase(cidade_do_campo, normalizar(self.vaga.titulo)):
            do_titulo = []  # "(Santo Amaro - São Paulo/SP)": o título confirma o campo; o resto é bairro
        for cidade in do_titulo:
            if cidade not in escritas:
                escritas.append(cidade)
        return escritas, do_titulo

    def _aceita(self, lugar: tuple[str, str]) -> bool:
        cidade, sigla = lugar
        return any(c == cidade and (not u or not sigla or u == sigla) for c, u in self.criterios.cidades)

    def descricao(self) -> None:
        if not self.vaga.descricao:
            self.alertas.append("sem descrição: abra o link para ler a vaga")


def avaliar(vaga: Vaga, criterios: Criterios, hoje: date) -> Avaliacao:
    juiz = _Juiz(vaga, criterios, hoje)
    juiz.datas()
    juiz.palavras()
    juiz.salario()
    juiz.contrato()
    juiz.estagio()
    juiz.empresa()
    juiz.lugar()
    juiz.descricao()
    return Avaliacao(vaga, tuple(juiz.descarte), tuple(juiz.alertas))


# ---- vagas repetidas --------------------------------------------------------------------------------

PREFERENCIA_DE_FONTE = {"gupy": 0, "link": 1, "99jobs": 2}


def chave_de_repeticao(vaga: Vaga) -> tuple[str, str, str]:
    return normalizar(vaga.titulo), normalizar(vaga.empresa), normalizar(vaga.cidade)


def _melhor_primeiro(vagas: Sequence[Vaga]) -> list[Vaga]:
    """Com descrição antes; depois a fonte com mais dados; depois a coleta mais recente."""
    por_coleta = sorted(vagas, key=lambda v: v.coletada_em, reverse=True)
    return sorted(por_coleta, key=lambda v: (0 if v.descricao else 1, PREFERENCIA_DE_FONTE.get(v.fonte, 9)))


def separar_repetidas(vagas: Sequence[Vaga]) -> tuple[list[Vaga], list[tuple[Vaga, Vaga]]]:
    """Devolve (vagas únicas, [(repetida, vaga que ficou)]). A mesma vaga é reconhecida pelo link
    ou pelo mesmo cargo, empresa e cidade (ex.: anunciada na Gupy e na 99jobs)."""
    ficam: list[Vaga] = []
    por_chave: dict[tuple[str, str, str], Vaga] = {}
    por_link: dict[str, Vaga] = {}
    repetidas: list[tuple[Vaga, Vaga]] = []
    for vaga in _melhor_primeiro(vagas):
        chave = chave_de_repeticao(vaga)
        identificavel = all(chave[:2])  # sem cargo ou empresa, não dá para dizer que é a mesma
        dona = por_link.get(vaga.link) or (por_chave.get(chave) if identificavel else None)
        if dona is not None:
            repetidas.append((vaga, dona))
            continue
        ficam.append(vaga)
        por_link[vaga.link] = vaga
        if identificavel:
            por_chave[chave] = vaga
    ordem = {id(v): i for i, v in enumerate(vagas)}
    return sorted(ficam, key=lambda v: ordem[id(v)]), repetidas


DIAS_PARA_REPUBLICADA = 14
_SEM_DATA = date.min


def _data(texto: str) -> date:
    """Data ISO, ou _SEM_DATA se o texto não for uma data."""
    try:
        return date.fromisoformat(texto)
    except ValueError:
        return _SEM_DATA


def republicadas(repetidas: Iterable[tuple[Vaga, Vaga]]) -> dict[str, str]:
    """{id da vaga que ficou: alerta} para a vaga anunciada de novo na mesma fonte (outro código, mesmo
    cargo, empresa e cidade) com 14 dias ou mais de diferença. Pode ser vaga que nunca fecha (ideia do
    career-ops): vira alerta, nunca descarte."""
    datas: dict[str, set[str]] = {}
    for repetida, dona in repetidas:
        if repetida.fonte == dona.fonte and repetida.id != dona.id and repetida.publicada_em:
            datas.setdefault(dona.id, {dona.publicada_em} - {""}).add(repetida.publicada_em)
    alertas: dict[str, str] = {}
    for id_, todas in datas.items():
        validas = sorted(d for d in todas if _data(d) != _SEM_DATA)
        if len(validas) < 2:
            continue
        primeira, ultima = validas[0], validas[-1]
        if (_data(ultima) - _data(primeira)).days >= DIAS_PARA_REPUBLICADA:
            alertas[id_] = (
                f"vaga republicada: a mesma vaga já tinha sido anunciada em {primeira}; "
                "pode ser vaga que nunca fecha, confira"
            )
    return alertas


# ---- recortes da busca (filtros do próprio site) ------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Recorte:
    """Uma busca no site, com os filtros que o próprio site aplica. Vazio = sem esse filtro.

    ``estado``: por extenso ('' = Brasil todo); ``cidades``: nomes normalizados das cidades aceitas
    nesse estado; ``niveis`` e ``regimes``: os do perfil (o site tira os níveis que a pessoa não aceita);
    ``so_pcd``: só vagas abertas a PcD (a pessoa pediu vagas afirmativas). Cada site usa os filtros que
    tem (ver ``infra/fontes``)."""

    modalidades: frozenset[str] = frozenset()
    estado: str = ""
    cidades: tuple[str, ...] = ()
    niveis: frozenset[str] = frozenset()
    regimes: frozenset[str] = frozenset()
    so_pcd: bool = False


SEM_RECORTE = Recorte()  # busca sem filtro nenhum


def _so_filtro(modalidades: frozenset[str]) -> frozenset[str]:
    return frozenset() if modalidades >= frozenset(MODALIDADES) else modalidades


def recortes_da_busca(criterios: Criterios) -> tuple[Recorte, ...]:
    """Remoto no Brasil todo; híbrido e presencial só nos estados das cidades aceitas (a Gupy filtra por
    estado; ideia do career-ops). Se alguma cidade aceita não tem estado conhecido, ou não há cidades,
    fica a busca de sempre, sem estado."""
    aceitas = criterios.modalidades or frozenset(MODALIDADES)
    no_local = aceitas - {"remoto"}

    def recorte(modalidades: frozenset[str], estado: str = "", cidades: tuple[str, ...] = ()) -> Recorte:
        return Recorte(
            modalidades, estado, cidades, criterios.niveis, criterios.regimes, criterios.vagas_afirmativas
        )

    ufs = sorted({u for _, u in criterios.cidades})
    if not no_local or not ufs or "" in ufs:
        return (recorte(_so_filtro(aceitas)),)
    recortes = [recorte(frozenset({"remoto"}))] if "remoto" in aceitas else []
    return (
        *recortes,
        *(
            recorte(
                frozenset(no_local),
                nome_do_estado(u),
                tuple(sorted(c for c, uf_da_cidade in criterios.cidades if uf_da_cidade == u)),
            )
            for u in ufs
        ),
    )


def juntar_recortes(recortes: Sequence[Recorte]) -> Recorte:
    """Um recorte só, sem estado nem cidades, para o site que não filtra por lugar."""
    if not recortes:
        return Recorte()
    modalidades = (
        frozenset()
        if any(not r.modalidades for r in recortes)
        else _so_filtro(frozenset().union(*(r.modalidades for r in recortes)))
    )
    primeiro = recortes[0]
    return Recorte(modalidades, niveis=primeiro.niveis, regimes=primeiro.regimes, so_pcd=primeiro.so_pcd)
