---
description: Lê as vagas que passaram nos filtros (IA leitor-vagas), dá a nota de 0 a 100 (script; boa = acima de 60) e faz as perguntas sobre requisitos incertos
argument-hint: "[id da pessoa (opcional)]"
---

Execute o /triar do JobFinder seguindo as regras do `CLAUDE.md`. A IA (leitor-vagas) só lê as vagas; nota, lista e perguntas são do script.

## 0. Confirmar a pessoa

- Se `$ARGUMENTS` não estiver vazio, rode `python jf.py usar $ARGUMENTS`.
- Rode `python jf.py ativa`. Se der erro, rode `python jf.py lista`, pergunte com quem trabalhar e pare.
- Comece sua resposta com **"Pessoa: <nome>"**. Use só a pasta que o comando mostrou (`<pasta>`).

## 1. Ler as vagas (script + IA)

Rode `python jf.py triar`. Se não houver vagas esperando leitura, pule para o passo 2. Para cada lote que ele mostrar, chame o agente **leitor-vagas** com **pasta:** `<pasta>` e **lote:** os nomes do lote, exatamente como o script mostrou. Os lotes podem rodar ao mesmo tempo.

## 2. Nota (script)

Rode `python jf.py nota` e mostre o resumo em linguagem simples (quantas boas, acima de 60, quantas abaixo, "verificar" e "perguntar"). Se avisar de avaliação ignorada (JSON com erro), apague esse `vagas/avaliacao/<vaga>.json` e volte ao passo 1 só para ela.

## 3. Perguntas (script)

Se houver vagas "perguntar", peça para a pessoa rodar **no terminal dela** `python jf.py perguntas`: ele pergunta um requisito por vez, grava cada resposta e refaz as notas. Você não consegue rodá-lo (ele espera a pessoa digitar).

Se ela preferir responder pelo chat: leia `<pasta>vagas/perguntas.md`, faça uma pergunta por requisito, numa mensagem só, e para cada resposta rode `python jf.py responder "<requisito exatamente como em perguntas.md>" sim|nao "<onde e quando, nas palavras dela>"`; no fim, `python jf.py nota`. **Nunca invente a resposta.**

## 4. Fim

Rode `python jf.py guia` e mostre o próximo passo. A lista fica em `<pasta>vagas/vagas.csv` (abre no Excel); a escolha das vagas para a candidatura é da pessoa.
