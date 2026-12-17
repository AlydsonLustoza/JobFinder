# Guia de uso do JobFinder

Este guia explica, passo a passo, o que é preciso para o JobFinder funcionar, como instalar e como usar no dia a dia. Não é preciso saber programar: basta copiar os comandos.

Para detalhes técnicos, veja o [README](README.md); para as regras de negócio, o [plano](PLANO-busca-emprego.md).

## Sumário

1. [O que o JobFinder faz (e o que não faz)](#1-o-que-o-jobfinder-faz-e-o-que-não-faz)
2. [O que é preciso para funcionar](#2-o-que-é-preciso-para-funcionar)
3. [Instalação (uma vez só)](#3-instalação-uma-vez-só)
4. [Como rodar os comandos](#4-como-rodar-os-comandos)
5. [Primeira vez com uma pessoa](#5-primeira-vez-com-uma-pessoa)
6. [Buscar e avaliar vagas](#6-buscar-e-avaliar-vagas)
7. [Preparar as candidaturas](#7-preparar-as-candidaturas)
8. [Depois de enviar: acompanhamento](#8-depois-de-enviar-acompanhamento)
9. [Rotina de cada semana](#9-rotina-de-cada-semana)
10. [Onde ficam os arquivos](#10-onde-ficam-os-arquivos)
11. [Problemas comuns](#11-problemas-comuns)
12. [Atualizar o programa](#12-atualizar-o-programa)

## 1. O que o JobFinder faz (e o que não faz)

O JobFinder ajuda uma ou mais pessoas a procurar emprego:

1. lê o currículo da pessoa e monta um **currículo base** (a fonte de verdade de tudo o que vem depois);
2. **busca vagas** em sites que permitem robôs (Gupy, 99jobs, CIEE e Cia de Talentos) e descarta as que não servem;
3. dá uma **nota de 0 a 100** para cada vaga (boa = acima de 60);
4. para cada vaga escolhida, prepara um **currículo ajustado (Word)** e uma **mensagem de apresentação**;
5. ajuda a **acompanhar** as candidaturas enviadas e prepara o rascunho do follow-up (mensagem de retorno).

O que ele **nunca** faz:

- **enviar** candidatura, e-mail ou mensagem: ele só prepara rascunhos; quem envia é a pessoa;
- **inventar** experiência, curso, data, empresa ou ferramenta: tudo vem do currículo ou das respostas da pessoa; quando falta alguma informação, ele pergunta;
- **digitar senha** ou passar por login, captcha ou bloqueio de site.

Quem faz o quê:

- **Script** (o programa em Python, `jf.py`): tudo o que segue regra fixa (cadastro, busca, filtros, nota, conferências, arquivos).
- **IA** (Claude, dentro do Claude Code): só ler texto livre (currículo, descrição da vaga) e escrever texto novo (currículo ajustado e mensagem).
- **Você / a pessoa**: responder às perguntas, escolher as vagas, conferir o currículo no Word e enviar.

## 2. O que é preciso para funcionar

| O quê | Para quê | Obrigatório? |
|---|---|---|
| Computador com Windows 10 ou 11 | o programa foi feito e testado no Windows (também deve rodar em macOS e Linux) | sim |
| [Python](https://www.python.org/downloads/) 3.12 ou mais novo | roda o programa | sim |
| [uv](https://docs.astral.sh/uv/) | instala as bibliotecas do programa num ambiente separado | sim |
| [Git](https://git-scm.com/downloads) | baixa e atualiza o programa | sim (ou baixe o ZIP pelo GitHub) |
| [Claude Code](https://claude.com/claude-code) e uma conta da Anthropic com acesso a ele | a parte de IA: `/setup`, `/triar` e `/apply` | sim, para ler currículo e escrever candidaturas |
| Java 17 ou mais novo (ex.: [Eclipse Temurin](https://adoptium.net/)) | o corretor de português (LanguageTool) | recomendado; sem ele, a conferência fica "incompleta" |
| Internet | busca de vagas, IA e a instalação | sim |
| Espaço em disco: cerca de 1 GB | bibliotecas (~150 MB) e o corretor de português (~400 MB) | sim |
| Microsoft Word (ou LibreOffice) | abrir e conferir o currículo `.docx` | sim, para a pessoa conferir |
| Excel (ou LibreOffice) | abrir a lista de vagas (`vagas.csv`) | opcional |

O currículo da pessoa pode estar em **Word (.docx)**, **PDF**, **Markdown (.md)** ou **texto (.txt)**. PDF escaneado (imagem) também serve: a IA lê direto.

## 3. Instalação (uma vez só)

Abra o **PowerShell** (menu Iniciar → digite "PowerShell") e siga os passos.

**3.1. Python.** Instale pelo site oficial. Na primeira tela do instalador, marque **"Add python.exe to PATH"**. Confira:

```powershell
python --version
```

**3.2. uv.**

```powershell
python -m pip install uv
```

**3.3. Baixar o JobFinder.** Escolha a pasta onde ele vai ficar (exemplo: Documentos) e baixe:

```powershell
cd $HOME\Documents
git clone https://github.com/AlydsonLustoza/JobFinder.git
cd JobFinder
```

Sem Git: no GitHub, botão **Code → Download ZIP**, extraia e abra o PowerShell dentro da pasta.

**3.4. Instalar as bibliotecas.** Cria a pasta `.venv` com tudo o que o programa precisa, nas versões testadas:

```powershell
python -m uv sync
```

**3.5. Java (para o corretor de português).** Instale o Eclipse Temurin 21 (LTS). No instalador, ative **"Set JAVA_HOME variable"** e **"Add to PATH"**. Depois **feche e abra o PowerShell de novo** e confira:

```powershell
java -version
```

**3.6. Corretor de português (LanguageTool).** Baixa uma vez só (cerca de 400 MB) do site oficial; depois roda só no seu computador, sem mandar texto para a internet:

```powershell
python -m uv run python -c "import language_tool_python as l; l.LanguageTool('pt-BR').close()"
```

**3.7. Claude Code.** Instale pelo [site oficial](https://claude.com/claude-code) (aplicativo para computador ou linha de comando) e entre com a sua conta. Abra o Claude Code **na pasta do JobFinder**: é de lá que ele lê as regras do projeto (`CLAUDE.md`) e os comandos `/setup`, `/triar`, `/apply` e `/pessoa`.

**3.8. Teste final.**

```powershell
python -m uv run jf.py --versao
```

Deve aparecer `JobFinder` e a versão (a data, por exemplo `2026.12.17`).

## 4. Como rodar os comandos

Há dois tipos de comando:

**Comandos de script** rodam no PowerShell, dentro da pasta do JobFinder. Use sempre o Python do ambiente do projeto, de um destes jeitos:

- antes de cada comando: `python -m uv run jf.py <comando>`;
- ou ative o ambiente uma vez por janela e use o atalho:

```powershell
.venv\Scripts\Activate.ps1
```

Depois disso, `python jf.py <comando>` funciona até fechar a janela. (Se o Windows bloquear o script, rode uma vez `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.)

Neste guia os comandos aparecem como `python jf.py ...`, com o ambiente ativado.

**Comandos de IA** (`/setup`, `/triar`, `/apply`, `/pessoa`) são digitados na conversa do **Claude Code**. Você também pode pedir em linguagem normal, por exemplo "busca vagas para a Ana" ou "prepara as candidaturas das vagas boas".

**Perdeu o fio?** Rode a qualquer momento:

```powershell
python jf.py guia
```

Ele mostra o que já foi feito, o que falta e o próximo passo, dizendo quem faz: **[você]**, **[script]** ou **[IA]**. Não muda nada.

**Uma pessoa por vez.** Todo comando trabalha com a **pessoa ativa**:

| Comando | O que faz |
|---|---|
| `python jf.py lista` | lista as pessoas cadastradas |
| `python jf.py ativa` | mostra quem é a pessoa ativa |
| `python jf.py usar <id>` | troca a pessoa ativa |

## 5. Primeira vez com uma pessoa

**5.1. Cadastrar.**

```powershell
python jf.py novo "Nome Completo"
```

Cria a pasta `pessoas/<id>/` (o id é o nome sem acentos, com hifens) e já ativa a pessoa.

**5.2. Colocar o currículo** dela na pasta `pessoas/<id>/entrada/`.

**5.3. Montar o perfil.** No Claude Code, digite `/setup`. Ele segue o `guia` e, em ordem:

1. converte o currículo para texto e gera o **formulário** `pessoas/<id>/entrada/formulario.md`, já preenchido com o que deu para tirar do currículo;
2. **a pessoa responde o formulário**: abre o arquivo num editor de texto (Bloco de Notas serve), marca `[X]` nas opções e escreve depois dos dois-pontos; salva e avisa. Ali ficam os cargos desejados, tipo de contrato (CLT, PJ, estágio...), modalidade (remoto, híbrido, presencial), cidades aceitas, salário mínimo, escolaridade, idiomas e se é PcD;
3. a IA (perfilador) lê o currículo e aponta o que está faltando;
4. **perguntas**: a pessoa responde às perguntas sobre o currículo (ver abaixo);
5. a IA escreve o **currículo base** (`pessoas/<id>/curriculo-base.md`) e o script confere se nada foi inventado;
6. o script mostra um **resumo do perfil** em linguagem simples.

**Peça para a pessoa ler o `curriculo-base.md`** e apontar qualquer erro: tudo o que vem depois sai dele.

**Como responder às perguntas.** Há dois jeitos, e as respostas valem o mesmo:

- **No terminal (recomendado):** a pessoa roda `python jf.py perguntas`. Aparece uma pergunta por vez; cada resposta é gravada na hora. **Enter** pula a pergunta; **Ctrl+C** para (dá para continuar depois).
- **Pelo chat do Claude Code:** peça "faz as perguntas aqui, uma por uma". O Claude grava cada resposta com as palavras da pessoa.

Responda com detalhes: "sim, no trabalho na empresa X, de 2022 a 2024" vale mais que "sim". Toda resposta fica em `pessoas/<id>/entrada/respostas.md` e pode ir para o currículo. Resposta "não" nunca entra no currículo.

## 6. Buscar e avaliar vagas

**6.1. Buscar.**

```powershell
python jf.py buscar
```

Busca na Gupy, na 99jobs, no CIEE (estágio e jovem aprendiz) e na Cia de Talentos (estágio e trainee) para cada cargo desejado, já com os filtros do perfil. Demora alguns minutos: o robô espera 5 segundos entre uma página e outra para não sobrecarregar os sites. Se um site bloquear ou pedir captcha, ele para naquele site e avisa.

Para buscar num só site: `python jf.py buscar gupy` (ou `99jobs`, `ciee`, `ciadetalentos`).

As vagas que não servem são descartadas na hora (golpe, salário baixo, cidade fora da lista, contrato ou modalidade não aceitos, vaga encerrada, estágio de outro nível de ensino...). O motivo fica em `pessoas/<id>/vagas/descartadas.csv`.

**Achou uma vaga em outro site** (InfoJobs, Indeed, Vagas.com, Catho, Glassdoor, site da empresa)? Cole o link:

```powershell
python jf.py link "https://endereço-da-vaga"
```

**6.2. Dar a nota.** No Claude Code, digite `/triar`. A IA lê cada vaga que passou e diz o que a pessoa tem ou não tem de cada requisito; o script dá a nota de 0 a 100:

| Parte da nota | Pontos |
|---|---|
| cargo combina com o desejado | 30 |
| requisitos que a pessoa tem | 30 |
| salário | 15 |
| empresa identificada | 15 |
| clareza da vaga | 10 |

Regras importantes: sem metade dos requisitos obrigatórios, a nota fica no máximo em 60; vaga que exige um curso específico diferente do da pessoa fica com nota 0.

**6.3. Requisitos em dúvida.** Quando a vaga pede algo que não está no currículo nem nas respostas (ex.: "Excel avançado"), a vaga não é descartada: vira **pergunta**. Responda como no passo 5 (`python jf.py perguntas` ou pelo chat). Só são feitas as perguntas que podem mudar o resultado. Depois de responder, a nota é refeita sem IA.

**6.4. Ver a lista.** Abra `pessoas/<id>/vagas/vagas.csv` no Excel. Cada linha tem empresa, cargo, cidade, nota, status e o link. Você pode escrever nas colunas **Nota** e **Observações**, e na coluna **Status** escrever `descartada pela pessoa` para tirar uma vaga da lista: o programa preserva o que você escreve.

## 7. Preparar as candidaturas

**7.1. Escolher as vagas.**

```powershell
python jf.py preparar
```

Lista as vagas boas (nota acima de 60), com o código de cada uma (ex.: `gupy-4022708ded`). A escolha é da pessoa.

**7.2. Gerar.** No Claude Code: `/apply` seguido dos códigos (ou `/apply boas` para todas as boas). Para cada vaga:

1. o script cria a pasta da candidatura;
2. a IA (redator) escreve o currículo ajustado para a vaga e a mensagem de apresentação;
3. o script **confere**: tudo tem origem no currículo base ou nas respostas? O cargo e a empresa estão certos? O português está correto?
4. se aparecer algum dado sem origem, vira pergunta de confirmação para a pessoa (sim = fica; não = sai do texto);
5. o script gera o **Word** (`curriculo.docx`, em Times New Roman).

Também dá para pedir um **currículo geral** (sem vaga, com tudo o que a pessoa tem), bom para cadastro em sites:

```powershell
python jf.py geral
```

e depois pedir ao Claude Code "escreve o currículo geral".

**7.3. Conferir e enviar (a pessoa).** Cada candidatura fica em `pessoas/<id>/candidaturas/<empresa>-<cargo>-<código>/`:

- `curriculo.docx`: **abra no Word e leia tudo antes de enviar**;
- `mensagem.md`: a mensagem de apresentação, para colar no e-mail ou no site;
- `vaga.md`: o texto da vaga e o link para se candidatar;
- `conferencia.md`: o resultado da conferência e os avisos.

O envio é **sempre manual**, pela própria pessoa, no site da vaga.

## 8. Depois de enviar: acompanhamento

| Quando | Comando |
|---|---|
| enviou a candidatura | `python jf.py enviada <código>` (ou com a data: `python jf.py enviada <código> 2026-12-20`) |
| a empresa respondeu | `python jf.py retorno <código> "chamaram para entrevista dia 05/01"` |
| ver o que está sem resposta | `python jf.py pendentes` (padrão: mais de 7 dias; mude com `--dias 10`) |
| rascunho de mensagem de retorno | `python jf.py followup <código>` → grava `followup.md` na pasta da candidatura |

O resumo de todas as candidaturas fica em `pessoas/<id>/acompanhamento.md`.

## 9. Rotina de cada semana

1. `python jf.py usar <id>` (se trabalha com mais de uma pessoa)
2. `python jf.py buscar` → vagas novas
3. `/triar` no Claude Code → notas e perguntas
4. `python jf.py perguntas` → a pessoa responde
5. `/apply` com as vagas escolhidas → currículos e mensagens
6. a pessoa confere no Word, envia e registra com `python jf.py enviada <código>`
7. `python jf.py pendentes` → quem está sem resposta; `followup` se for o caso

Se mudar algo no perfil (cargos, cidades, salário), edite o formulário, rode `python jf.py preferencias` e depois `python jf.py filtrar` para refazer os filtros nas vagas já buscadas.

## 10. Onde ficam os arquivos

Tudo de uma pessoa fica em `pessoas/<id>/`. Essa pasta **nunca vai para o GitHub** (é privada, só no seu computador). Faça cópia de segurança dela se quiser guardar.

| Arquivo | O que é |
|---|---|
| `entrada/` | currículo original, formulário, respostas da pessoa |
| `perfil.yml` | o perfil usado nos filtros (gerado pelo formulário; não edite à mão) |
| `curriculo-base.md` | o currículo base, fonte de verdade |
| `vagas/vagas.csv` | a lista de vagas com nota e link (abre no Excel) |
| `vagas/descartadas.csv` | as vagas descartadas e o motivo |
| `candidaturas/` | uma pasta por vaga, com currículo, mensagem e conferência |
| `acompanhamento.md` | situação de cada candidatura enviada |

## 11. Problemas comuns

| O que aparece | O que fazer |
|---|---|
| `ModuleNotFoundError: No module named 'yaml'` (ou `docx`, `requests`) | o comando rodou fora do ambiente do projeto: use `python -m uv run jf.py ...` ou ative o `.venv` (seção 4) |
| `python` não é reconhecido | reinstale o Python marcando "Add python.exe to PATH" e abra o PowerShell de novo |
| `Nenhuma pessoa ativa` | `python jf.py lista` e depois `python jf.py usar <id>` |
| conferência "incompleta": não achei o Java | instale o Java (passo 3.5) e **abra o terminal de novo** |
| conferência "incompleta": LanguageTool não instalado | rode o passo 3.6 |
| a busca parou com "bloqueio" ou "captcha" | o site barrou o robô; tente outro dia. O programa nunca contorna bloqueio |
| uma vaga aparece como "verificar" | falta informação clara (ex.: "remoto" só no título); o motivo está na coluna Alertas. Abra o link e decida |
| a vaga pede login para ver os detalhes | o robô não entra; abra o link no navegador e, se quiser, cole a descrição para o Claude ler |
| o comando `perguntas` não aceita digitar no Claude Code | ele precisa de alguém digitando: rode no PowerShell, ou peça as perguntas pelo chat |
| quero ver mais detalhes de um erro | acrescente `--debug`: `python jf.py --debug <comando>` |

## 12. Atualizar o programa

```powershell
git pull
python -m uv sync
python jf.py --versao
```

A versão é a data em que saiu (ex.: `2026.12.17`). O que mudou em cada uma está no [MUDANCAS.md](MUDANCAS.md). A atualização não mexe na pasta `pessoas/`.
