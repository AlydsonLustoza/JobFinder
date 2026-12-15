"""Erros esperados. A mensagem de cada um já está pronta para ser mostrada à pessoa."""


class ErroJobFinder(Exception):
    """Base dos erros esperados do sistema."""


class SemPessoaAtiva(ErroJobFinder):
    pass


class PessoaNaoEncontrada(ErroJobFinder):
    pass


class EntradaInvalida(ErroJobFinder):
    pass


class PerfilAusente(ErroJobFinder):
    pass


class CurriculoNaoEncontrado(ErroJobFinder):
    pass


class ArquivoEmUso(ErroJobFinder):
    """O arquivo está aberto em outro programa (ex.: Excel) e não pode ser gravado."""


class ErroDaFonte(ErroJobFinder):
    """Base dos problemas ao buscar vagas numa fonte."""


class BloqueioDoSite(ErroDaFonte):
    """O site bloqueou, pediu captcha ou login. A fonte para e não tenta de novo hoje."""


class ProibidoPeloRobots(ErroDaFonte):
    """O robots.txt não permite o acesso. A fonte é desligada."""


class PaginaMudou(ErroDaFonte):
    """A página não tem mais o formato esperado. O robô precisa ser ajustado."""


class ErroDeRede(ErroDaFonte):
    """Falha de conexão, tempo esgotado ou resposta inesperada."""


class CorretorIndisponivel(ErroJobFinder):
    """O corretor de português (LanguageTool local) não pôde rodar (ex.: Java não encontrado)."""
