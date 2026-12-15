---
description: Monta o perfil da pessoa ativa. Lê o currículo, faz as perguntas e gera perfil.yml e curriculo-base.md
argument-hint: "[id da pessoa (opcional)]"
---

Execute o /setup do JobFinder seguindo as regras do `CLAUDE.md`.

## 0. Confirmar a pessoa

- Se `$ARGUMENTS` não estiver vazio, rode `python jf.py usar $ARGUMENTS`.
- Rode `python jf.py ativa`.
  - Se der erro (não há pessoa ativa), rode `python jf.py lista`, mostre o resultado e pergunte com quem trabalhar ou se é uma pessoa nova (para isso, use `/pessoa nova Nome`). Pare.
  - Se der certo, comece sua resposta com **"Pessoa: <nome>"**. Daqui em diante, use só a pasta que o comando mostrou (`<pasta>`).

## 1. Encontrar o currículo

Rode `python jf.py curriculo`.
- Se ele disser que não há currículo, peça para colocar o arquivo em `<pasta>entrada/` e pare.
- Se houver mais de um, mostre a lista e peça para deixar só o currículo certo em `<pasta>entrada/`. Depois, rode o comando de novo.
- Se der certo, o script mostra o caminho do currículo. Arquivos DOCX já saem convertidos para `curriculo.txt`.

Se `<pasta>perfil.yml` já existir, pergunte se a pessoa quer refazer o perfil do zero ou só atualizar. Para atualizar, pule para o passo 3 e faça apenas as perguntas novas.

## 2. Análise

Chame o subagente `perfilador` com: "pasta: <pasta>; etapa: analise; currículo: <caminho>".

## 3. Perguntas (uma rodada só)

Mostre as perguntas que o perfilador devolveu numa única mensagem, numeradas e em linguagem simples. Diga que a pessoa pode responder tudo num único texto e pular o que não quiser responder.

Quando ela responder, grave as respostas **com as palavras dela** em `<pasta>entrada/respostas.md`, separadas pelo número de cada pergunta. Não interprete nem complete nada.

## 4. Geração

Chame o subagente `perfilador` com: "pasta: <pasta>; etapa: gerar; currículo: <caminho>".

## 5. Conferência

1. Rode `python jf.py validar`. Se aparecer ERRO, chame o perfilador de novo (etapa `gerar`) e informe os erros. Faça isso no máximo 2 vezes.
2. Rode `python jf.py resumo` e mostre o resultado à pessoa.
3. Se o `validar` mostrou AVISO sobre informação importante (cargos, tipo de contrato, salário), faça só essas perguntas, acrescente as respostas em `<pasta>entrada/respostas.md` e rode a etapa `gerar` de novo. Faça isso no máximo uma vez.
4. Peça à pessoa para ler `<pasta>curriculo-base.md` e apontar qualquer erro. Esse arquivo é a fonte de verdade de tudo o que vem depois.
