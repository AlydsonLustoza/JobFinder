# JobFinder: busca de emprego assistida, para várias pessoas

Lê o currículo de uma pessoa, busca vagas e gera currículos e mensagens ajustados para cada vaga. Cada pessoa tem a própria escolaridade, os próprios cargos desejados e os próprios filtros. Desenho do sistema e regras de negócio (filtros, nota, conferência): `PLANO-busca-emprego.md`; a seção 0 mostra a situação de cada fase e as pendências. Guia para quem usa (requisitos, instalação, dia a dia): `GUIA-DE-USO.md`; manter atualizado quando um comando, requisito ou passo mudar.

## Script primeiro, IA só onde for preciso (muito importante)

- Tudo o que segue uma regra fixa é feito por script Python (`jf.py` e `src/jobfinder/`): cadastro, conversão de arquivos, formulário, busca, filtros, nota, pastas, DOCX, conferências e lembretes.
- A IA só entra para entender texto livre (currículo, descrição da vaga) ou escrever texto novo (currículo ajustado, mensagem, follow-up, entrevista), e devolve dados simples (sim/não, listas, classificações) sempre que possível. Quem soma a nota e grava os arquivos finais é o script.
- Antes de pedir algo à IA, verificar se já existe (ou deveria existir) um script para isso.

## Padrões de código (valem para todo código novo ou alterado)

Prioridade: código claro e testado, depois seguro, e só então otimizar o que o profiler apontar.

**Arquitetura**
- Layout `src/` com `pyproject.toml`. Pacote `jobfinder` em camadas:
  - `dominio/`: regras puras (sem disco, rede nem relógio: a data entra por parâmetro); utilidades de texto em `dominio/texto.py`;
  - `servicos/`: casos de uso, com as dependências recebidas por parâmetro;
  - `infra/`: arquivos, CSV, HTTP, DOCX; robôs em `infra/fontes/`;
  - `contratos.py`: `Protocol`s entre as camadas; `cli.py`: monta as dependências e mostra as mensagens.
- Domínio não importa serviços nem infra; serviços não importam infra (só os contratos). Sem estado global nem imports circulares.
- Dados modelados com `dataclasses` (ex.: `Vaga`, `LinhaVaga`, `EstadoFonte`), não com dicionários soltos.
- Robô novo = classe em `infra/fontes/` com `nome`, `filtra_estado` e `buscar(navegador, termo, recorte, pagina)`, e uma função pura `interpretar(html, url)` testada com HTML de exemplo.
- Antes de escrever um utilitário, procurar se já existe um (evitar cópias da mesma lógica em vários módulos).

**Qualidade**
- Type hints em tudo; `mypy --strict`, `ruff format` e `ruff check` sem avisos (inclui regras de segurança e proíbe `print`).
- `pytest` (`tests/unit/`, `tests/integracao/`), sem internet; cobertura medida (hoje 677 testes, 98%).
- Mensagens pela biblioteca `logging`. Erros esperados herdam de `ErroJobFinder` e mostram só a mensagem; nada de `except:` vazio; stack trace só com `--debug`.
- Ambiente isolado com `uv` (`.venv`), dependências fixadas em `uv.lock`.

**Segurança**
- Nenhum segredo no código (variáveis de ambiente ou `.env`, fora do git). Só `yaml.safe_load` e `json`; nunca `eval`, `exec` ou `pickle`; `subprocess` só com lista de argumentos e `shell=False`.
- Validar toda entrada externa (páginas, YAML, CSV). Texto vindo de site recebe proteção contra fórmula no CSV.
- Ids de pessoa não podem sair de `pessoas/`. Gravação de arquivos sempre atômica.

**Verificação** (antes de dar uma tarefa por concluída; o `pre-commit` roda as mesmas antes de cada commit):
```
python -m uv run ruff format .
python -m uv run ruff check .
python -m uv run mypy
python -m uv run pytest
python -m uv run bandit -q -c pyproject.toml -r src
python -m uv run pip-audit
```

**Git e GitHub**
- Repositório público https://github.com/AlydsonLustoza/JobFinder (desde 2026-12-17; branch `main`); `gh` instalado e logado. Commits com o e-mail anônimo do GitHub (`user.email` deste repositório), nunca o e-mail pessoal.
- Commit e push só quando o usuário pedir. Nunca pular o pre-commit (`--no-verify`).
- **Versão = data** (decisão do usuário, 2026-12-17): `AAAA.MM.DD` no `version` do `pyproject.toml`, o único lugar com o número (`jobfinder.versao` lê de lá; `jf.py --versao` mostra). Em cada push com mudança no programa: a versão passa a ser a data do dia (segunda versão no mesmo dia: `.2`), `uv lock`, uma entrada em `MUDANCAS.md` em linguagem simples (a mais nova no topo) e a marca no git com o mesmo número (`git tag -a AAAA.MM.DD`, enviada com o push). O plano não tem número próprio.
- `pessoas/`, `.pessoa-ativa`, `.env` e `.venv` nunca vão para o git. Antes de cada commit, conferir que nenhum dado pessoal ou segredo entrou.

## Situação atual (2026-12-17)

- Fases 1 (Base) e 2 (Busca) concluídas. Fases 3 (leitura e nota) e 4 (candidatura) implementadas e testadas de ponta a ponta com duas pessoas fictícias (2026-12-16: 6 candidaturas aprovadas, com DOCX); faltam as conferências manuais (vagas boas; 10 primeiros currículos). Fase 5: `guia`, `perguntas`, `enviada`, `retorno`, `pendentes` e `followup` prontos (script); falta `/interview`.
- Nota de 0 a 100 desde 2026-12-16 (boa = acima de 60; antes eram letras A a D).
- Pessoas cadastradas: as fictícias de teste `caio-ficticio-mendes` e `caio-ficticio-mendes-dois` (2026-12-16). O teste com uma pessoa real (2026-12-15 e 16, considerado falha) foi encerrado e a pasta enviada para a Lixeira. Resultados e diagnóstico na seção 0 do plano. Em 2026-12-17, teste com outra pessoa real (Biblioteconomia; remoto ou presencial na região metropolitana de Belém), retomado com os robôs novos e **encerrado** no mesmo dia: perguntas respondidas pelo chat, 9 candidaturas e um currículo geral aprovados, com DOCX (resultado na seção 0 do plano). Os dados dela ficam em `pessoas/` (id só lá, fora do git). Não apagar.
- Java (Eclipse Temurin 21) gravado em `JAVA_HOME` e no `Path` do usuário em 2026-12-16, para o LanguageTool.
- Limite de uma busca por dia removido de vez em 2026-12-17 (decisão do usuário); continuam a pausa de 5 s, o robots.txt e as paradas por bloqueio.
- Em 2026-12-17: robôs do CIEE e da Cia de Talentos (endereços de dados das buscas públicas, autorizados pelo usuário), estágio só do nível que a pessoa cursa, áreas afins pela Cine Brasil do MEC e curso obrigatório diferente = nota 0.

## Uma pessoa por vez (muito importante)

- Cada pessoa tem uma pasta `pessoas/<id>/`. A pessoa ativa fica em `.pessoa-ativa`, controlada pelo `jf.py` (ou por `/pessoa`).
- **Todo comando começa com `python jf.py ativa`**, e a resposta começa com "Pessoa: <nome>". Sem pessoa ativa, pergunte com quem trabalhar. Nunca adivinhe.
- Cada script e agente recebe a pasta da pessoa e só lê e grava dentro dela. Nunca misture dados de pessoas diferentes; ao trocar de pessoa, não use nada da anterior.
- Nada é padrão: escolaridade, contrato, modalidade, nível, idiomas e salário vêm do `perfil.yml` de cada pessoa.

## Regras fixas (valem para todos os agentes e scripts)

- Português do Brasil, linguagem simples, termos técnicos explicados (ex.: "PJ (você emite nota fiscal como empresa)").
- **Nunca inventar** experiência, curso, data, empresa, cargo, ferramenta ou certificado. Só reorganizar o que está em `curriculo-base.md` ou em `entrada/respostas.md`. Na dúvida, perguntar.
- **Respostas da pessoa valem tanto quanto o currículo base.** Toda resposta (setup ou perguntas sobre vagas) é gravada na hora em `entrada/respostas.md`, com data e rodada, e já pode ser usada no currículo.
- **Trava contra invenção.** Todo dado do currículo gerado precisa de origem no currículo base ou nas respostas. Dado sem origem vira pergunta de confirmação: confirmado, vai para `respostas.md`; não confirmado, sai do texto.
- **Nunca enviar** candidatura, e-mail ou mensagem: só rascunhos. O envio é sempre manual.
- Nunca digitar senha de plataforma nem contornar login, captcha ou bloqueio. Se um site pedir login, parar e avisar.
- **Robô só onde não é proibido** (decisão de 2026-12-15): só onde os termos de uso não proíbem robôs ou scraping **e** o robots.txt não bloqueia a busca (hoje Gupy, 99jobs, CIEE e Cia de Talentos). Uso pessoal, não comercial. Limites: até `paginas_por_cargo` páginas por termo (padrão 3, máximo 5; na Gupy divididas entre a busca remota e a de cada estado, pelo menos uma para cada), pausa de 5 s, sem login, sem endereços internos (exceções decididas pelo usuário: os endereços de dados das buscas públicas da Gupy, `portal.gupy.io/api/job-search/jobs`, em 2026-12-16, e do CIEE, `api.ciee.org.br/vagas/vitrine-vaga/publicadas`, e da Cia de Talentos, `vagas.ciadetalentos.com.br/applicant/rest/applicant/authentication/filter`, em 2026-12-17; o `private-api` da Gupy e as áreas logadas do CIEE e da plataforma Globe continuam proibidos), reler o robots.txt a cada rodada, parar em 403/429/captcha. Nas outras plataformas (InfoJobs, Indeed, Vagas.com, Catho, Glassdoor): só link colado (`jf.py link`), desde que o robots.txt deixe, nunca IP ou rede interna. Plataforma nova só recebe robô depois de verificar termos e robots.txt e registrar na seção 6 do plano. Alertas por e-mail não serão feitos.
- Pessoas fictícias de teste: todos os dados inventados e marcados como fictícios; nunca usar os dados delas para outra pessoa.
- Registrar a fonte (URL) e a data de coleta de cada vaga.
- Vaga ambígua (ex.: "remoto" só no título) fica "verificar", com o motivo em Alertas.
- **Verificar com robô antes de perguntar** (decisão do usuário, 2026-12-17): antes de perguntar algo à pessoa sobre uma vaga, o script tenta ler a página da própria vaga com robô, onde é permitido (o `triar` abre a página das vagas da 99jobs sem texto; o robô da Cia de Talentos abre a página do programa e segue os links encurtados dela até o próprio site). Onde não há robô permitido (página do CIEE, que pede login; Bettha, cujos termos proíbem robôs; sites de empresas), a vaga fica "verificar" e o agente principal pode ler a página pedida pela pessoa, sem login e sem preencher nada.
- **Requisito incerto: perguntar antes de julgar.** O que a vaga pede e não está no currículo base, nas respostas nem no perfil não descarta nem baixa a nota: a vaga fica "perguntar", e o `jf.py perguntas` (no terminal da pessoa; pelo chat, o agente principal) faz uma pergunta por requisito, agrupando as vagas. Não vale para `requisitos_que_nao_tem`. Só pergunta o que pode mudar o resultado (2026-12-17): se nem com "sim" em todos os incertos a nota passaria de 60, a vaga fica abaixo na hora, sem perguntas.
- Regras de negócio decididas pelo usuário (detalhes nas seções 8.2, 9 e 10 do plano): soft skill pedida pela vaga conta como "tem", sem exemplo inventado; curso de formação pedido pela vaga é comparado pelo script com o curso do perfil (outro curso = "não tem"; se o curso é obrigatório, a nota vai a 0, desde 2026-12-17; "áreas afins" = mesma área específica da Cine Brasil 2018 do INEP/MEC, em `dominio/cine_brasil.py`); nível igual ou maior atende ao pedido, menos no estágio, que é só do nível que a pessoa cursa (médio, técnico ou superior; desde 2026-12-17, `dominio/estagio.py`; o semestre mínimo do estágio é só observação); nota de 0 a 100, boa = acima de 60 (só as boas seguem para a candidatura); sem metade dos requisitos obrigatórios, nota limitada a 60; vaga confidencial é descartada; vaga "remota" que pede presença conta como híbrida; vaga exclusiva para PcD sai para quem não disse que é PcD (2026-12-17); quem pede vagas afirmativas (`vagas_afirmativas`) recebe só vagas abertas a PcD; currículo sem limite de páginas, DOCX em Times New Roman.
- Correção de português: LanguageTool local (`language_tool_python`, `pt-BR`, Java no PATH ou `JAVA_HOME`). Nunca o serviço online.

## Arquivos de cada pessoa (`pessoas/<id>/`) e quem escreve neles

| Arquivo | Quem escreve |
|---|---|
| `info.yml` | `jf.py novo` |
| `entrada/` | a pessoa (currículo original, formulário respondido); `curriculo` (`curriculo.txt`); `formulario` (`formulario.md`); perfilador (`analise.md`, `habilidades.yml`); `preferencias`, `responder`, `confirmar`, `perguntas` e agente principal (`respostas.md`, só acrescentando); `responder` (`requisitos.yml`); `perguntas` (`perguntas-feitas.yml`: o que já foi perguntado, respondido ou pulado) |
| `perfil.yml` | só `jf.py preferencias` (formulário + `entrada/habilidades.yml`); segue `modelos/perfil-modelo.yml` |
| `curriculo-base.md` | perfilador (conferido por `conferir-base` → `entrada/conferencia-base.md`) |
| `vagas/bruto/` | `buscar` e `link` (`<fonte>.json`, 60 dias; `link.json`; `controle.json`; `detalhes.json`) |
| `vagas/candidatas.json`, `vagas/descartadas.csv` | `filtrar` |
| `vagas/vagas.csv` (Excel; ";", UTF-8 com BOM) | `filtrar` e `nota`; Nota, Observações e status escritos à mão são preservados |
| `vagas/avaliacao/entrada/<vaga>.md` | `triar` |
| `vagas/avaliacao/<vaga>.json` | leitor-vagas |
| `vagas/perguntas.md` | `nota` |
| `candidaturas/<empresa>-<cargo>-<código>/` | `preparar` (`vaga.md`, `vaga.json`); redator (`corpo.md`, `mensagem.md`); `conferir` e `docx` (`curriculo.md` = partes fixas + `corpo.md`); `conferir` (`conferencia.md`; corrige acentos em `corpo.md` e `mensagem.md`); `confirmar` (tira dado negado de itens de lista do `corpo.md`); agente principal (`revisao.md`, opcional); `docx` (`curriculo.docx`); `enviada`, `retorno` (`acompanhamento.json`); `followup` (`followup.md`) |
| `acompanhamento.md` | `pendentes` (refeito a partir dos `acompanhamento.json`), nunca um agente paralelo |

Agentes e scripts se comunicam por arquivos. Dois agentes nunca escrevem no mesmo arquivo.

## Agentes de IA (`.claude/agents/`)

| Agente | Função | Modelo |
|---|---|---|
| perfilador | lê currículo, perfil e respostas; aponta lacunas; grava `curriculo-base.md` e `entrada/habilidades.yml` (nunca o `perfil.yml`) | o mais capaz |
| leitor-vagas | só vagas que passaram nos filtros: requisitos (tem / não tem / incerto), cargo (0 a 30), empresa identificada, exigências do texto, golpe sutil (a clareza é do script) | Sonnet |
| redator | `corpo.md` (só o que muda por vaga; o script junta nome, contato obrigatório, Formação e Idiomas; habilidades por último) e `mensagem.md` para UMA vaga, só com currículo base e respostas; rodada 2 corrige o que `conferencia.md` aponta; também o currículo geral (`candidaturas/geral/`: tudo o que a pessoa tem, sem vaga) | Opus |
| revisor (opcional, só se a pessoa pedir) | só exagero ou mudança de sentido; não tem Write | Sonnet |

## Scripts: `python jf.py <comando>`

| Comando | O que faz |
|---|---|
| `novo "Nome"`, `lista`, `usar <id>`, `ativa` | cadastro e pessoa ativa |
| `guia` | o que falta fazer para a pessoa e o próximo passo, com quem faz cada um (você, script ou IA); não grava nada |
| `perguntas` | faz no terminal, uma por vez, as perguntas pendentes (do perfilador e as pendências do perfil, dados sem origem do currículo base e das candidaturas, requisitos incertos) e grava cada resposta na hora, como `responder` e `confirmar`; Enter pula, Ctrl+C para. A pessoa roda no terminal dela (o agente não consegue: o comando espera a pessoa digitar) |
| `curriculo` | encontra o currículo e converte DOCX e PDF para texto (PDF escaneado vai direto para a IA) |
| `formulario [--refazer]`, `preferencias` | gera o formulário já preenchido; lê as respostas e grava o `perfil.yml` (pergunta 8 vai para `respostas.md`) |
| `validar`, `resumo` | confere o `perfil.yml`; mostra o perfil em linguagem simples |
| `buscar [fonte]` | robôs da Gupy, da 99jobs, do CIEE (estágio e aprendiz nas cidades aceitas) e da Cia de Talentos (estágio e trainee, lista inteira uma vez por rodada; abre a página do programa no próprio site quando a lista não traz os requisitos) para os cargos desejados (com os filtros do site: modalidade; híbrido e presencial só nos estados das cidades aceitas, e na 99jobs só nessas cidades; na 99jobs, também o nível), descrição da 99jobs e filtro. Teste sem pessoa: `--teste "cargo" --saida <pasta>` (fora de `pessoas/`) |
| `filtrar` | deduplica e aplica os filtros de novo (ex.: depois de mudar o perfil) |
| `link <endereço>` | lê a página de uma vaga achada pela pessoa e filtra |
| `triar [--sem-internet]` | antes, tenta abrir com robô a página das vagas que vieram sem texto (99jobs); depois prepara as vagas que o leitor-vagas ainda não leu, em lotes de 20 |
| `nota` | nota de 0 a 100 (boa = acima de 60), status no `vagas.csv` e perguntas em `perguntas.md` |
| `responder "<requisito>" sim\|nao [detalhes]` | grava a resposta da pessoa; a nota é refeita sem IA |
| `preparar [<código> ...] [--boas] [--forcar]` | sem código: lista as vagas boas (nota acima de 60); com código: cria a pasta da candidatura (só as boas, salvo `--forcar`) |
| `geral` | prepara o currículo geral (com tudo, sem vaga) em `candidaturas/geral/`; o redator escreve, e `conferir geral` e `docx geral` funcionam como numa candidatura (sem cobrar empresa e cargo); não entra no acompanhamento nem no guia |
| `conferir <código>` | monta o `curriculo.md` (partes fixas + `corpo.md`); trava contra invenção, cargo trocado na experiência, empresa e cargo, palavra-chave, português → `conferencia.md`; corrige sozinho erro de acento com uma só correção |
| `confirmar "<dado>" sim\|nao [detalhes] [--vaga <código>]` | grava a resposta sobre um dado sem origem; "não" com `--vaga` já tira o dado dos itens curtos de lista do currículo |
| `docx <código>` | gera `curriculo.docx`; avisa se o texto não foi aprovado ou mudou depois da conferência |
| `conferir-base` | trava contra invenção no `curriculo-base.md` (original, respostas e formulário) → `entrada/conferencia-base.md` |
| `enviada <código> [AAAA-MM-DD]`, `retorno <código> "<resposta>"` | registra o envio (feito pela pessoa) e a resposta da empresa em `acompanhamento.json` |
| `pendentes [--dias N]` | candidaturas sem resposta há mais de N dias (padrão 7); refaz `acompanhamento.md` |
| `followup <código>` | rascunho de follow-up por modelo fixo, sem IA → `followup.md` |

## Comandos

- `/pessoa`: lista, cadastra (`/pessoa nova Nome`) ou troca (`/pessoa <id>`) a pessoa ativa.
- **Quem conduz é o script** (2026-12-16): `guia` diz o próximo passo e `perguntas` faz as perguntas à pessoa. Os comandos de IA só chamam os agentes quando o guia pede; perguntar pelo chat (`responder`, `confirmar`) fica para quando a pessoa preferir.
- `/setup [id]`: segue o `guia`: formulário (`curriculo`, `formulario`, `preferencias`) → perfilador (análise) → `perguntas` → perfilador (geração) → `preferencias` de novo → `conferir-base` → `perguntas` → `validar` e `resumo`.
- `/triar`: `triar` → leitor-vagas por lote → `nota` → `perguntas` (a pessoa, no terminal) → `guia`.
- `/apply [códigos|boas]`: escolha das vagas → `preparar` → redator (até 5 ao mesmo tempo) → `conferir` → `perguntas` → `conferir` → redator rodada 2 (máximo 2 rodadas) → revisor (opcional) → `docx` → `guia`.
- `/interview`: fase 5, ainda não implementado. O follow-up é por script (`followup`), sem IA. A busca (`buscar`, `filtrar`, `link`) é por script, sem comando de IA.
