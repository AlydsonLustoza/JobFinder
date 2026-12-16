---
description: Lê as vagas que passaram nos filtros (IA leitor-vagas), dá a nota A a D (script) e faz as perguntas sobre requisitos incertos
argument-hint: "[id da pessoa (opcional)]"
---

Execute o /triar do JobFinder seguindo as regras do `CLAUDE.md`. Script primeiro: a IA (leitor-vagas) só lê as vagas e devolve dados simples; quem dá a nota e grava a lista é o script.

## 0. Confirmar a pessoa

- Se `$ARGUMENTS` não estiver vazio, rode `python jf.py usar $ARGUMENTS`.
- Rode `python jf.py ativa`. Se der erro, rode `python jf.py lista`, pergunte com quem trabalhar e pare.
- Comece sua resposta com **"Pessoa: <nome>"**. Daqui em diante, use só a pasta que o comando mostrou (`<pasta>`).

## 1. Preparar a leitura (script)

Rode `python jf.py triar`. Ele aplica os filtros, grava o texto de cada vaga que a IA ainda não leu em `<pasta>vagas/avaliacao/entrada/` e mostra os lotes (até 20 vagas cada).
- Se disser que não há vagas esperando leitura, pule para o passo 3.

## 2. Ler as vagas (IA)

Para cada lote, chame o agente **leitor-vagas** com:
- **pasta:** `<pasta>`
- **lote:** os nomes do lote, exatamente como o script mostrou.

Os lotes podem rodar ao mesmo tempo (cada um grava só os próprios arquivos). Uma vaga já lida não é lida de novo: o script só manda as que ainda não têm `vagas/avaliacao/<vaga>.json`.

## 3. Nota (script)

Rode `python jf.py nota`. Mostre à pessoa, em linguagem simples:
- quantas vagas ficaram com A, B, C e D (só A e B seguem para a candidatura);
- quantas estão "verificar" (algo para conferir, ver a coluna Alertas) e quantas "perguntar";
- se o script avisar de avaliação ignorada (JSON com erro), apague esse `vagas/avaliacao/<vaga>.json` e volte ao passo 1 só para ela.

## 4. Perguntas (agente principal)

Se houver vagas "perguntar", leia `<pasta>vagas/perguntas.md`.
- Faça **uma pergunta por requisito**, todas numa mensagem só, em linguagem simples e explicando termos técnicos. Exemplo: "3 vagas pedem Excel avançado (tabela dinâmica, PROCV). Você sabe usar? Onde aprendeu ou usou, e quando?"
- Não pergunte o que a pessoa já disse que não tem (`requisitos_que_nao_tem`).
- **Nunca invente a resposta.** Espere a pessoa responder.

Para cada resposta, rode na hora:
`python jf.py responder "<requisito exatamente como em perguntas.md>" sim|nao "<onde e quando, nas palavras da pessoa>"`

Isso grava a resposta em `entrada/respostas.md` (vale como origem para o currículo) e em `entrada/requisitos.yml`. Depois de todas as respostas, rode `python jf.py nota` de novo e mostre o resultado novo. Se a pessoa contou algo que deve entrar no currículo base, sugira rodar o perfilador (etapa gerar) depois.

## 5. Fim

Mostre onde está a lista (`<pasta>vagas/vagas.csv`, abre no Excel) e as vagas A e B (cargo, empresa, link). A escolha das vagas para a candidatura é da pessoa.
