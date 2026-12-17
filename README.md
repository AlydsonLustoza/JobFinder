# JobFinder

Busca de emprego assistida, para várias pessoas. O JobFinder lê o currículo de uma pessoa, busca vagas, separa as que combinam com o perfil dela e prepara, para cada vaga escolhida, um currículo ajustado e uma mensagem de apresentação.

O que o JobFinder **nunca** faz:

- **enviar candidatura, e-mail ou mensagem**: ele só prepara rascunhos; quem envia é a pessoa;
- **inventar** experiência, curso, data, empresa, cargo ou ferramenta: todo dado do currículo gerado precisa vir do currículo da pessoa ou das respostas dela;
- **digitar senha** ou contornar login, captcha ou bloqueio de site.

Projeto de uso pessoal, não comercial.

**Vai usar o programa?** Leia o [Guia de uso](GUIA-DE-USO.md): requisitos, instalação passo a passo, o dia a dia e problemas comuns.

## Sumário

- [Guia de uso (documento separado)](GUIA-DE-USO.md)
- [Como funciona](#como-funciona)
- [Instalação](#instalação)
- [Passo a passo](#passo-a-passo)
- [Comandos](#comandos)
- [Onde buscamos vagas](#onde-buscamos-vagas)
- [Como a nota é dada](#como-a-nota-é-dada)
- [Estrutura do projeto](#estrutura-do-projeto)
- [Desenvolvimento](#desenvolvimento)
- [Privacidade](#privacidade)
- [Situação atual](#situação-atual)
- [Versões](#versões)

## Como funciona

**Script primeiro, IA só onde for preciso.** Tudo o que segue uma regra fixa (cadastro, busca, filtros, nota, conferências, arquivos) é feito por script Python. A IA só entra para entender texto livre (o currículo, a descrição da vaga) ou escrever texto novo (o currículo ajustado e a mensagem). Detalhes: [princípio do plano](PLANO-busca-emprego.md#1-princípio-script-primeiro-ia-só-onde-for-preciso) e [divisão entre script e IA](PLANO-busca-emprego.md#3-divisão-entre-script-e-ia).

**Uma pessoa por vez.** Cada pessoa tem a própria pasta em `pessoas/<id>/`, com o próprio perfil (escolaridade, cargos desejados, contrato, modalidade, cidades, salário). Nada é padrão: os filtros vêm do perfil de cada pessoa, e os dados de uma pessoa nunca são usados para outra.

O caminho de uma pessoa ([fluxo completo](PLANO-busca-emprego.md#2-fluxo-completo)):

1. **Perfil** (`/setup`): o script lê o currículo e gera um formulário já preenchido; a pessoa responde; a IA (perfilador) monta o currículo base; o script confere se nada foi inventado.
2. **Busca** (`jf.py buscar`): robôs buscam vagas na Gupy, na 99jobs, no CIEE e na Cia de Talentos para os cargos desejados, já com os filtros do próprio site; o script descarta o que não serve (golpe, salário baixo, cidade fora, contrato não aceito...).
3. **Nota** (`/triar`): a IA (leitor-vagas) lê as vagas que passaram e diz o que a pessoa tem ou não tem de cada requisito; o script dá a nota de 0 a 100 (boa = acima de 60). Requisito em dúvida vira pergunta para a pessoa.
4. **Candidatura** (`/apply`): para as vagas boas (nota acima de 60), a IA (redator) escreve a parte do currículo que muda por vaga e a mensagem; o script monta o currículo completo, confere tudo e gera o DOCX.
5. **Acompanhamento**: a pessoa envia por conta própria e registra (`enviada`, `retorno`); o script lista as candidaturas sem resposta e faz o rascunho do follow-up.

## Instalação

Requisitos:

- Python 3.12 ou mais novo e o [uv](https://docs.astral.sh/uv/) (gerenciador de ambiente e dependências);
- para a correção de português do `jf.py conferir`: Java 17 ou mais novo (por exemplo, Eclipse Temurin) no `PATH` ou em `JAVA_HOME`.

```
python -m uv sync
```

Isso cria a pasta `.venv` com as dependências fixadas no [uv.lock](uv.lock). Depois, instale uma vez o LanguageTool local (corretor de português; o texto nunca vai para o serviço online):

```
python -m uv run python -c "import language_tool_python as l; l.LanguageTool('pt-BR').close()"
```

Os comandos de script usam o Python do ambiente do projeto: `python -m uv run jf.py <comando>`, ou ative o ambiente (`.venv\Scripts\Activate.ps1`) e use `python jf.py <comando>`. Os comandos de IA (`/setup`, `/triar`, `/apply`, `/pessoa`) rodam dentro do [Claude Code](https://claude.com/claude-code), aberto na pasta do projeto. Instalação detalhada: [Guia de uso](GUIA-DE-USO.md#3-instalação-uma-vez-só).

## Passo a passo

```
python jf.py novo "Nome Completo"     # cadastra e ativa a pessoa
```

1. Coloque o currículo (DOCX, PDF, MD ou TXT) em `pessoas/<id>/entrada/` e rode `/setup` no Claude Code.
2. `python jf.py buscar` para buscar e filtrar vagas. A lista fica em `pessoas/<id>/vagas/vagas.csv` (abre no Excel).
3. `/triar` para a nota das vagas e as perguntas sobre requisitos.
4. `/apply` para preparar as candidaturas das vagas boas (nota acima de 60). Cada uma fica em `pessoas/<id>/candidaturas/<empresa>-<cargo>-<código>/`, com `curriculo.docx` e `mensagem.md`.
5. Depois de enviar: `python jf.py enviada <código>`; quando a empresa responder: `python jf.py retorno <código> "<resposta>"`.

Em qualquer momento, `python jf.py guia` mostra o que falta fazer e o próximo passo, e diz quem faz cada um: você, o script ou a IA. As perguntas que só a pessoa pode responder (sobre o currículo, os requisitos das vagas e os dados sem origem) são feitas no terminal, uma por vez, por `python jf.py perguntas`; cada resposta é gravada na hora.

Todo comando trabalha com a **pessoa ativa**: `python jf.py ativa` mostra quem é, e `python jf.py usar <id>` troca.

## Comandos

Scripts (`python jf.py <comando>`, código em [cli.py](src/jobfinder/cli.py)):

| Comando | O que faz |
|---|---|
| `novo "Nome"`, `lista`, `usar <id>`, `ativa` | cadastra, lista e troca a pessoa ativa |
| `guia` | mostra o que falta fazer e o próximo passo (não grava nada) |
| `perguntas` | faz no terminal as perguntas pendentes e grava cada resposta na hora |
| `curriculo` | acha o currículo e converte DOCX e PDF para texto |
| `formulario`, `preferencias` | gera o formulário já preenchido; lê as respostas e grava o `perfil.yml` |
| `validar`, `resumo` | confere o perfil; mostra o perfil em linguagem simples |
| `buscar [fonte]` | busca vagas na Gupy, na 99jobs, no CIEE e na Cia de Talentos e aplica os filtros |
| `filtrar` | aplica os filtros de novo (por exemplo, depois de mudar o perfil) |
| `link <endereço>` | lê a página de uma vaga achada pela pessoa em outro site |
| `triar`, `nota` | prepara as vagas para a IA ler; dá a nota de 0 a 100 |
| `responder "<requisito>" sim\|nao` | grava a resposta da pessoa sobre um requisito |
| `preparar`, `conferir`, `confirmar`, `docx` | prepara a candidatura, confere o texto, grava confirmações e gera o DOCX |
| `conferir-base` | confere se o currículo base não inventou nada |
| `enviada`, `retorno`, `pendentes`, `followup` | registra envio e resposta, lista o que está sem resposta, rascunho de follow-up |

A lista completa, com todas as opções, está no [CLAUDE.md](CLAUDE.md#scripts-python-jfpy-comando).

Comandos de IA, no Claude Code ([.claude/commands](.claude/commands)):

| Comando | O que faz |
|---|---|
| [`/pessoa`](.claude/commands/pessoa.md) | lista, cadastra ou troca a pessoa ativa |
| [`/setup`](.claude/commands/setup.md) | monta o perfil e o currículo base |
| [`/triar`](.claude/commands/triar.md) | lê as vagas, dá a nota e faz as perguntas sobre requisitos |
| [`/apply`](.claude/commands/apply.md) | prepara as candidaturas das vagas escolhidas |

Agentes de IA ([.claude/agents](.claude/agents)): [perfilador](.claude/agents/perfilador.md) (currículo base), [leitor-vagas](.claude/agents/leitor-vagas.md) (requisitos de cada vaga), [redator](.claude/agents/redator.md) (currículo ajustado e mensagem) e [revisor](.claude/agents/revisor.md) (revisão opcional).

## Onde buscamos vagas

Robô só onde os termos de uso não proíbem robôs e o robots.txt não bloqueia a busca. Hoje:

| Site | Como |
|---|---|
| Gupy | robô ([gupy.py](src/jobfinder/infra/fontes/gupy.py)): 100 vagas por pedido, filtro de modalidade e de estado |
| 99jobs | robô ([n99jobs.py](src/jobfinder/infra/fontes/n99jobs.py)): filtros de modalidade, estado, cidade, nível e vagas afirmativas para PcD |
| CIEE | robô ([ciee.py](src/jobfinder/infra/fontes/ciee.py)): estágio e jovem aprendiz da Vitrine de Vagas pública, por cidade aceita (só híbrido ou presencial) |
| Cia de Talentos | robô ([cia_de_talentos.py](src/jobfinder/infra/fontes/cia_de_talentos.py)): programas de estágio e trainee do Painel de Vagas público, lista inteira uma vez por rodada, sem os encerrados; abre a página do programa no próprio site quando a lista não traz os requisitos |
| InfoJobs, Indeed, Vagas.com, Catho, Glassdoor | só link colado (`jf.py link`), uma vaga por vez, a pedido da pessoa |

Limites dos robôs: até `paginas_por_cargo` páginas por cargo (padrão 3), pausa de 5 segundos entre páginas, sem login (no CIEE, na Cia de Talentos e na Gupy, só o endereço de dados que a busca pública usa, com autorização do usuário), e param na hora diante de bloqueio ou captcha. Estágio só passa se for do nível que a pessoa cursa (médio, técnico ou superior). A verificação de cada site e os limites completos estão em [Fontes de vagas](PLANO-busca-emprego.md#6-fontes-de-vagas).

## Como a nota é dada

- **Filtros eliminatórios** (script): golpe, salário abaixo do mínimo, contrato ou modalidade não aceitos, cidade fora da lista, vaga confidencial, vaga encerrada ou com mais de 30 dias. Na dúvida, a vaga não é descartada: fica para "verificar". Ver [Filtros eliminatórios](PLANO-busca-emprego.md#9-filtros-eliminatórios).
- **Nota de 0 a 100, boa acima de 60** (script, com a leitura da IA): cargo (30), requisitos que a pessoa tem (30), salário (15), empresa identificada (15) e clareza da vaga (10). Só as vagas boas seguem para a candidatura; sem metade dos requisitos obrigatórios, a nota fica limitada a 60. Requisito em dúvida vira pergunta antes de qualquer nota. Ver [Nota de aderência](PLANO-busca-emprego.md#10-nota-de-aderência-0-a-100) e [Requisitos incertos](PLANO-busca-emprego.md#101-requisitos-incertos).
- **Conferência do currículo gerado** (script): trava contra invenção, cargo trocado, palavra-chave da vaga e português. O redator corrige no máximo duas vezes; depois, a pessoa decide. Ver [Conferência do currículo](PLANO-busca-emprego.md#82-conferência-do-currículo-gerado-jfpy-conferir).

## Estrutura do projeto

| Caminho | O que tem |
|---|---|
| [jf.py](jf.py) | ponto de entrada dos comandos |
| [src/jobfinder/dominio](src/jobfinder/dominio) | regras puras: filtros, nota, conferências, currículo (sem disco, rede nem relógio) |
| [src/jobfinder/servicos](src/jobfinder/servicos) | casos de uso: busca, filtro, candidatura, acompanhamento |
| [src/jobfinder/infra](src/jobfinder/infra) | arquivos, navegador, DOCX, corretor de português; robôs em [infra/fontes](src/jobfinder/infra/fontes) |
| [src/jobfinder/contratos.py](src/jobfinder/contratos.py) | as interfaces entre as camadas |
| [modelos/perfil-modelo.yml](modelos/perfil-modelo.yml) | o modelo do perfil de cada pessoa |
| [tests](tests) | testes unitários e de integração, sem internet |
| [GUIA-DE-USO.md](GUIA-DE-USO.md) | guia para quem usa o programa |
| [MUDANCAS.md](MUDANCAS.md) | o que mudou em cada versão |
| `pessoas/` | os dados de cada pessoa (fora do git) |

Quem escreve em cada arquivo da pasta de uma pessoa: [CLAUDE.md](CLAUDE.md#arquivos-de-cada-pessoa-pessoasid-e-quem-escreve-neles).

## Desenvolvimento

Padrões de código e regras do projeto: [CLAUDE.md](CLAUDE.md#padrões-de-código-valem-para-todo-código-novo-ou-alterado). Antes de dar uma tarefa por concluída (o `pre-commit` roda as mesmas antes de cada commit):

```
python -m uv run ruff format .
python -m uv run ruff check .
python -m uv run mypy
python -m uv run pytest
python -m uv run bandit -q -c pyproject.toml -r src
python -m uv run pip-audit
```

## Privacidade

- Os dados das pessoas ficam em `pessoas/`, que nunca vai para o git ([.gitignore](.gitignore)), assim como `.pessoa-ativa`, `.env` e `.venv`.
- Nenhum segredo no código.
- A correção de português roda só no computador (LanguageTool local).

## Situação atual

Fases 1 (base) e 2 (busca) concluídas; fases 3 (nota) e 4 (candidatura) implementadas e testadas de ponta a ponta com duas pessoas fictícias (2026-12-16), faltando as conferências manuais; fase 5 (rotina) em andamento, com o `guia` e o `perguntas` conduzindo o processo. Em 2026-12-17, testes com uma pessoa real (híbrido e presencial) e dois sites novos (CIEE e Cia de Talentos). Detalhes e pendências: [Situação atual do plano](PLANO-busca-emprego.md#0-situação-atual-2026-12-17).

## Versões

A versão é a data em que saiu (ano.mês.dia, ex.: `2026.12.17`; uma segunda no mesmo dia ganha `.2`). Para ver a sua: `python jf.py --versao`. O que mudou em cada uma: [MUDANCAS.md](MUDANCAS.md).
