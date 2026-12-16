# JobFinder: busca de emprego assistida, para várias pessoas

Sistema que lê o currículo de uma pessoa, busca vagas e gera currículos e mensagens ajustados para cada vaga. Várias pessoas podem usar o sistema, cada uma com a própria escolaridade, os próprios cargos desejados e os próprios filtros. O plano completo (v4) está em `PLANO-busca-emprego.md`; a seção 0 dele mostra a situação atual de cada fase.

## Script primeiro, IA só onde for preciso (muito importante)

- Tudo o que segue uma regra fixa é feito por script Python (`jf.py` e o pacote `src/jobfinder/`): cadastro, conversão de arquivos, formulário, busca por robô ou link colado, filtros objetivos, nota, criação de pastas, DOCX, conferências e lembretes.
- A IA só entra para entender texto livre (currículo, descrição da vaga) ou escrever texto novo (currículo ajustado, mensagem, follow-up, entrevista).
- A IA devolve dados simples (sim/não, listas, classificações) sempre que possível. Quem soma a nota e grava os arquivos finais é o script.
- Antes de pedir algo à IA, verificar se já existe (ou deveria existir) um script para isso.

## Padrões de código (valem para todo código novo ou alterado)

Prioridade: primeiro código claro e testado, depois seguro, e só então otimizar o que o profiler apontar.

**Arquitetura**
- Layout `src/` com `pyproject.toml`. Pacote `jobfinder` em camadas, cada módulo com uma responsabilidade:
  - `dominio/`: regras puras (sem disco, sem rede, sem relógio: a data entra por parâmetro);
  - `servicos/`: casos de uso; recebem as dependências por parâmetro;
  - `infra/`: arquivos, CSV, HTTP, DOCX; robôs em `infra/fontes/`;
  - `contratos.py`: `Protocol`s entre as camadas; `cli.py`: monta as dependências e mostra as mensagens.
- Domínio não importa serviços nem infra; serviços não importam infra (só os contratos). Sem estado global nem imports circulares.
- Dados modelados com `dataclasses` (ex.: `Vaga`, `LinhaVaga`, `EstadoFonte`), não com dicionários soltos.
- Robô novo = nova classe em `infra/fontes/` com `nome` e `buscar(navegador, termo)`, e uma função pura `interpretar(html, url)` testada com HTML de exemplo.

**Qualidade**
- Type hints em tudo; `mypy --strict` sem erros. `ruff format` e `ruff check` sem avisos (inclui regras de segurança e proíbe `print`).
- Testes com `pytest` (unitários em `tests/unit/`, integração em `tests/integracao/`), sem acessar a internet; cobertura medida (hoje 428 testes, 98%).
- Mensagens pela biblioteca `logging`, nunca `print`. Erros esperados herdam de `ErroJobFinder` e mostram só a mensagem; nada de `except:` vazio; a pessoa nunca vê stack trace (só com `--debug`).
- Ambiente isolado com `uv` (`.venv`) e dependências fixadas em `uv.lock`.

**Segurança**
- Nenhum segredo no código: variáveis de ambiente ou `.env` (fora do git). Só `yaml.safe_load` e `json`; nunca `eval`, `exec` ou `pickle`; `subprocess` só com lista de argumentos e `shell=False`.
- Validar toda entrada externa (páginas dos sites, YAML, CSV). Texto vindo de site recebe proteção contra fórmula no CSV.
- Ids de pessoa não podem sair da pasta `pessoas/`. Gravação de arquivos sempre atômica.
- Auditar com `bandit` e `pip-audit` antes de entregar.

**Comandos de verificação** (rodar antes de dar uma tarefa por concluída):
```
python -m uv run ruff format .
python -m uv run ruff check .
python -m uv run mypy
python -m uv run pytest
python -m uv run bandit -q -c pyproject.toml -r src
python -m uv run pip-audit
```
O `pre-commit` (`.pre-commit-config.yaml`, já ativado) roda as mesmas checagens antes de cada commit.

**Git e GitHub**
- Repositório privado: https://github.com/AlydsonLustoza/JobFinder (branch `main`). GitHub CLI (`gh`) instalado e logado.
- Commit e push só quando o usuário pedir. Nunca pular o pre-commit (`--no-verify`).
- `pessoas/`, `.pessoa-ativa`, `.env` e `.venv` nunca vão para o git (`.gitignore`). Antes de cada commit, conferir que nenhum dado pessoal ou segredo entrou.

## Situação atual (2026-12-15)

- Fases 1 (Base) e 2 (Busca: `buscar`, `filtrar`, `link`, lista de municípios do IBGE) concluídas em 2026-12-15, com a conferência de 20 vagas feita pelo usuário.
- Fase 3 (leitura e nota) implementada em 2026-12-15: leitor-vagas (Sonnet), `triar`, `nota`, `responder`, `/triar`. Falta a conferência manual das vagas A e B.
- Fase 4 (candidatura) implementada em 2026-12-15: `preparar`, `conferir` (trava contra invenção + LanguageTool local), `confirmar`, `docx`, agentes redator (Opus) e revisor (Sonnet), `/apply`. Teste completo em 2026-12-15 com as duas pessoas fictícias (respostas fictícias às perguntas da fase 3, 4 candidaturas, redator, conferir, revisor, rodada 2 e DOCX; ver seção 0 do plano). Falta a conferência manual dos currículos gerados pelo usuário.
- Decisões da fase 4: a palavra-chave principal da vaga é o primeiro requisito obrigatório que a pessoa tem, citado com o nível real da pessoa; sugestão de estilo do LanguageTool só avisa (erro de ortografia, gramática e pontuação reprova). Decisões do usuário (2026-12-15): **o currículo não tem limite de páginas**; **nível igual ou maior atende ao pedido** (quem tem "Excel intermediário" ou "médio" tem "Excel básico"; o script e o leitor-vagas aplicam a regra); **fonte padrão do DOCX: Times New Roman**; **vaga de empresa confidencial ou sigilosa, ou com "confidencial" no título, é descartada pelo filtro**; **vaga "remota" que pede presença (ida presencial, suporte presencial, visitas, técnico de campo, carro próprio) conta como híbrida** (2026-12-16): sai para quem só aceita remoto (filtro do script e, depois da leitura da IA, a nota); **vaga exclusiva para PcD sai para quem respondeu que não é PcD** (pergunta 12 do formulário, campo `pcd` do perfil; sem resposta, só alerta); **vaga em que a pessoa não tem metade ou mais dos requisitos obrigatórios fica no máximo com nota C** (as duas de 2026-12-16).
- Decisões da fase 3: todo requisito incerto (obrigatório ou desejável) deixa a vaga em "perguntar"; requisito obrigatório que a pessoa não tem só baixa a nota e vira alerta; soft skills (proatividade, comunicação etc.) continuam como requisitos. **Decisão do usuário (2026-12-16): soft skill não precisa de comprovação**: se a vaga pede, conta como "tem" (não vira pergunta) e pode entrar no currículo, sem exemplo inventado; só fica de fora se a pessoa disse que não tem. A IA marca `comportamento: true` e o script também reconhece uma lista fixa de soft skills comuns.
- Pessoas cadastradas: só fictícias, `teste-ficticio` (ensino médio, CLT) e `teste-universitaria` (faculdade, estágio). As duas passaram pelo `/setup` completo.
- Ajuste temporário ativo: limite de uma busca por dia desligado (ver Regras fixas).
- Teste com uma pessoa real (2026-12-15 e 16, só remoto, ensino médio + tecnólogo em andamento): **considerado falha pelo usuário e encerrado**. Só 1 vaga B, depois de várias correções (filtro de modalidade do site, até 3 páginas por termo, soft skills sem comprovação, vaga "remota" com presença conta como híbrida, vaga exclusiva PcD, limite C, leitura de "forma remota", página sem dados organizados). Os dados dela ficam só em `pessoas/` (fora do git).
- Detalhes, pendências e decisões em aberto: seção 0 do plano.

## Uma pessoa por vez (muito importante)

- Cada pessoa tem uma pasta: `pessoas/<id>/`. A pessoa ativa fica gravada em `.pessoa-ativa` e é controlada pelo script `jf.py` (ou pelo comando `/pessoa`).
- **Todo comando começa com `python jf.py ativa`**, e a resposta começa com "Pessoa: <nome>". Se não houver pessoa ativa, pergunte com quem trabalhar. Nunca adivinhe.
- Cada script e cada agente recebe a pasta da pessoa e só lê e grava dentro dela. Nunca misture dados, vagas ou respostas de pessoas diferentes.
- Ao trocar de pessoa na mesma conversa, não use nada que veio da pessoa anterior.
- Nada é padrão. Escolaridade, tipo de contrato, modalidade, nível, idiomas e salário vêm do `perfil.yml` de cada pessoa, nunca de uma suposição.

## Regras fixas (valem para todos os agentes e scripts)

- Escrever sempre em português do Brasil, em linguagem simples, e explicar termos técnicos (ex.: "PJ (você emite nota fiscal como empresa)"). As pessoas que usam o sistema têm níveis de escolaridade diferentes.
- **Nunca inventar** experiência, curso, data, empresa, cargo, ferramenta ou certificado. Só reorganizar e destacar o que estiver em `curriculo-base.md` ou em `entrada/respostas.md` da pessoa. Na dúvida, perguntar.
- **Respostas da pessoa valem tanto quanto o currículo base.** Tudo o que a pessoa responder, em qualquer rodada (setup ou perguntas sobre vagas), é gravado na hora em `entrada/respostas.md`, com a data e a rodada, e já pode ser usado no currículo, mesmo antes de o perfilador atualizar o `curriculo-base.md`.
- **Trava contra invenção.** No currículo gerado, todo dado precisa ter origem no currículo base ou nas respostas. Dado sem origem não é aceito em silêncio nem tratado como mentira: vira pergunta de confirmação para a pessoa. Confirmado, vai para `respostas.md` e fica; não confirmado, sai do texto.
- **Nunca enviar** candidatura, e-mail ou mensagem. Só gerar rascunhos. O envio é sempre manual, feito pela pessoa.
- Nunca digitar senha de plataforma nem contornar login, captcha ou bloqueio. Se um site pedir login, parar e avisar.
- **Robô só onde não é proibido** (decisão do usuário em 2026-12-15). O robô de busca roda só nas plataformas cujos termos de uso não proíbem robôs, scraping ou acesso automatizado **e** cujo robots.txt não bloqueia a busca. Uso pessoal, não comercial. Limites de todo robô (seção 7.3 do plano): uma vez por dia, até 3 páginas por termo de busca (`paginas_por_cargo` em `[tool.jobfinder]`, máximo 5; decisão do usuário em 2026-12-15, antes era 1), pausa de 5 s, sem login, sem endereços internos, reler o robots.txt antes de cada rodada, parar em 403/429/captcha. Nas plataformas que proíbem robô: só link colado pela pessoa. Alertas por e-mail não serão feitos (decisão de 2026-12-15). Plataforma nova só recebe robô depois de verificar termos e robots.txt e registrar na tabela do plano.
- **TEMPORÁRIO (desde 2026-12-15): limite de uma busca por dia desligado** até o projeto ficar pronto, pela opção `limite_diario = false` em `[tool.jobfinder]` do `pyproject.toml`. O `jf.py buscar` avisa toda vez. Pausa de 5 s, robots.txt e paradas por bloqueio/captcha/login continuam valendo. **Religar (`limite_diario = true`) antes de usar com pessoas reais.**
- **Pessoas fictícias de teste:** `pessoas/teste-ficticio/` (ensino médio, CLT) e `pessoas/teste-universitaria/` (faculdade, estágio; currículo em PDF). Todos os dados são inventados e marcados como fictícios, inclusive as respostas às perguntas; servem só para testar o sistema. Nunca usar os dados delas para outra pessoa.
- Registrar a fonte (URL) e a data de coleta de cada vaga.
- Vaga ambígua (ex.: "remoto" só no título) recebe o status "verificar" e nunca recebe nota A.
- **Requisito incerto: perguntar antes de julgar.** Se a vaga pede algo (ferramenta, experiência, curso, habilidade) que não está em `curriculo-base.md`, em `respostas.md` nem em `perfil.yml` da pessoa, não descartar a vaga e não dar nota por causa disso. A pessoa pode ter esquecido de colocar. A vaga fica com o status "perguntar", e o agente principal faz uma única pergunta por requisito, agrupando as vagas. Isso não vale para o que a pessoa já disse que não tem (`requisitos_que_nao_tem`).
- Correção de português: LanguageTool local (`language_tool_python`, `pt-BR`, com Java instalado; se o Java não estiver no PATH, o script usa o `JAVA_HOME`). Nunca usar o serviço online, que mandaria o texto para fora.

## Arquivos de cada pessoa (`pessoas/<id>/`) e quem escreve neles

| Arquivo | Quem escreve |
|---|---|
| `info.yml` | `jf.py novo` |
| `entrada/` | a pessoa (currículo original, formulário respondido); `jf.py curriculo` (`curriculo.txt`); `jf.py formulario` (`formulario.md`); perfilador (`analise.md`, `habilidades.yml`); `jf.py preferencias`, `jf.py responder`, `jf.py confirmar` e agente principal (`respostas.md`, sempre acrescentando, nunca apagando); `jf.py responder` (`requisitos.yml`: requisitos que a pessoa respondeu ter ou não ter) |
| `perfil.yml` | só `jf.py preferencias`: parte fixa (cargos, contrato, modalidade, cidades, nível, salário, escolaridade, idiomas, horários, contato, palavras eliminatórias) vinda do formulário, mais `palavras_chave`, `requisitos_que_nao_tem` e `pendencias` vindas de `entrada/habilidades.yml` (gravado pelo perfilador); segue `modelos/perfil-modelo.yml` |
| `curriculo-base.md` | perfilador |
| `vagas/bruto/<fonte>.json`, `vagas/bruto/controle.json`, `vagas/bruto/detalhes.json` | `jf.py buscar` e `jf.py link` (um arquivo por fonte, vagas guardadas por 60 dias; `link.json` = links colados; o controle guarda a última rodada e os bloqueios; detalhes = descrição lida na página das vagas da 99jobs) |
| `vagas/candidatas.json` | `jf.py filtrar` |
| `vagas/avaliacao/entrada/<vaga>.md` | `jf.py triar` (texto da vaga para a IA ler) |
| `vagas/avaliacao/<vaga>.json` | leitor-vagas (IA), um arquivo por vaga |
| `vagas/vagas.csv` (abre no Excel; separador ";", UTF-8 com BOM) | `jf.py filtrar` (chamado também pelo `buscar` e pelo `link`), depois `jf.py nota`; só vagas que passaram no filtro, com status "novo" ou "verificar" (motivo na coluna Alertas). Nota, Observações e qualquer status escrito à mão são sempre preservados. Vaga com requisito incerto fica com Status "perguntar" |
| `vagas/descartadas.csv` | `jf.py filtrar` (vaga, link e motivo) |
| `vagas/perguntas.md` | `jf.py nota` |
| `candidaturas/<empresa>-<cargo>-<código>/` | `jf.py preparar` (`vaga.md` para o redator, `vaga.json` para os scripts); redator (`curriculo.md`, `mensagem.md`); `jf.py conferir` (`conferencia.md`); agente principal (`revisao.md`, com o parecer do revisor, opcional); `jf.py docx` (`curriculo.docx`) |
| `acompanhamento.md` | agente principal ou script; nunca um agente paralelo |

Agentes e scripts se comunicam por arquivos: um grava e o seguinte lê. Dois agentes nunca escrevem no mesmo arquivo.

## Agentes de IA (`.claude/agents/`)

| Agente | Função | Situação |
|---|---|---|
| perfilador | lê currículo, perfil e respostas, aponta lacunas, grava `curriculo-base.md` e `entrada/habilidades.yml` (nunca o `perfil.yml`) | pronto |
| leitor-vagas | só para vagas que passaram nos filtros do script: extrai requisitos (tem / não tem / incerto, com nomes padronizados), julga cargo (0 a 30) e clareza (0 a 10), marca empresa identificada, exigências do texto e golpe sutil. Modelo Sonnet | pronto |
| redator | escreve `curriculo.md` e `mensagem.md` para UMA vaga, só com o que está no currículo base e nas respostas; rodada 2 corrige o que o `conferencia.md` aponta. Modelo Opus | pronto |
| revisor (opcional) | só o que o script não pega: exagero ou mudança de sentido. Não tem Write. Modelo Sonnet | pronto |

Os antigos agentes "buscador" e "triador" não existem mais: viraram scripts.

## Scripts: `jf.py`

| Comando | O que faz | Situação |
|---|---|---|
| `python jf.py novo "Nome"` | cadastra a pessoa, cria as pastas e a deixa ativa | pronto |
| `python jf.py lista` | mostra as pessoas e a etapa de cada uma | pronto |
| `python jf.py usar <id>` | troca a pessoa ativa | pronto |
| `python jf.py ativa` | mostra a pessoa ativa, a pasta e a etapa | pronto |
| `python jf.py curriculo` | encontra o currículo e converte DOCX e PDF para texto (PDF escaneado vai direto para a IA) | pronto |
| `python jf.py validar` | confere o `perfil.yml` | pronto |
| `python jf.py resumo` | mostra o perfil em linguagem simples | pronto |
| `python jf.py formulario [--refazer]` | gera `entrada/formulario.md`, já preenchido com o perfil e o óbvio do currículo | pronto |
| `python jf.py preferencias` | lê o formulário e grava o `perfil.yml` (junta `entrada/habilidades.yml`); pergunta 8 vai para `respostas.md` | pronto |
| `python jf.py buscar [fonte]` | robô da Gupy e da 99jobs para os cargos desejados (se a pessoa não aceita todas as modalidades, usa o filtro de modalidade do próprio site, ex.: só remoto; até 3 páginas por termo); lê a descrição das vagas da 99jobs que passam nos filtros (até 20 por rodada) e filtra. Teste sem pessoa e sem filtro: `--teste "cargo" --saida <pasta>` (fora de `pessoas/`) | pronto |
| `python jf.py filtrar` | deduplica e aplica os filtros objetivos de novo (ex.: depois de mudar o perfil) | pronto |
| `python jf.py link <endereço>` | lê a página de uma vaga achada pela pessoa (qualquer site cujo robots.txt deixe) e filtra | pronto |
| `python jf.py triar` | prepara as vagas que o leitor-vagas ainda não leu, em lotes de 10 | pronto |
| `python jf.py nota` | soma a nota A–D, grava a letra e o status no `vagas.csv` e agrupa perguntas em `perguntas.md` | pronto |
| `python jf.py responder "<requisito>" sim\|nao [detalhes]` | grava a resposta da pessoa em `respostas.md` e `requisitos.yml`; a nota é refeita sem IA | pronto |
| `python jf.py preparar [<código> ...] [--ab] [--forcar]` | sem código: mostra as vagas A e B; com código: cria a pasta da candidatura, o `vaga.md` e o `vaga.json` (só A ou B, a menos que `--forcar`) | pronto |
| `python jf.py conferir <código>` | trava contra invenção, empresa e cargo na mensagem, palavra-chave, português (LanguageTool local) → `conferencia.md` (aprovado, confirmar, reprovado ou incompleto) | pronto |
| `python jf.py confirmar "<dado>" sim\|nao [detalhes] [--vaga <código>]` | grava em `respostas.md` a resposta da pessoa sobre um dado sem origem | pronto |
| `python jf.py docx <código>` | gera `curriculo.docx`; avisa se o texto não foi aprovado ou mudou depois da conferência | pronto |
| `python jf.py pendentes` | lista candidaturas sem resposta há mais de X dias | a fazer |

Filtros (quem aplica cada um) e cálculo da nota: seções 9 e 10 do plano.

## Fontes de vagas

Nenhuma plataforma tem API pública de vagas para candidatos (verificado em 2026-12-15). Fontes:
- **Com robô:** Gupy e 99jobs (termos não falam de robôs e o robots.txt não bloqueia).
- **Sem robô de busca:** InfoJobs e Indeed (termos proíbem robôs e scraping de forma explícita); Vagas.com e Catho (robots.txt bloqueia a busca). Para elas: só link colado.
- **Qualquer plataforma:** link de vaga colado pela pessoa (`jf.py link`): o script lê só aquela página, inclusive em InfoJobs e Indeed, desde que o robots.txt do site deixe (decisão do usuário em 2026-12-15). Nunca endereço IP ou de rede interna.
- **Portais de carreira das empresas-alvo:** caso a caso, verificando termos e robots.txt antes.

Cada fonte é um módulo em `src/jobfinder/infra/fontes/`. Detalhes na seção 7.3 do plano.

## Comandos

- `/pessoa`: lista, cadastra (`/pessoa nova Nome`) ou troca (`/pessoa <id>`) a pessoa ativa.
- `/setup [id]`: currículo → formulário (`formulario` + `preferencias`) → perfilador (análise, perguntas, geração) → `preferencias` de novo → `validar` e `resumo`.
- `/triar`: `triar` → leitor-vagas por lote → `nota` → uma pergunta por requisito incerto → `responder` → `nota`.
- `/apply [códigos|ab]`: escolha das vagas → `preparar` → redator (até 5 ao mesmo tempo) → `conferir` → uma pergunta por dado sem origem → `confirmar` → redator rodada 2 (máximo 2 rodadas) → revisor (opcional) → `docx`.
- `/interview`, `/followup`: fase 5 (ainda não implementados). A busca (`jf.py buscar`, `filtrar`, `link`) é por script e não precisa de comando de IA.
- Login por pessoa (site próprio): proposta da seção 12 do plano, ainda a decidir.
