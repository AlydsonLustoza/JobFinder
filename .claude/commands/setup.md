---
description: Monta o perfil da pessoa ativa. Lê o currículo, faz as perguntas e gera perfil.yml e curriculo-base.md
argument-hint: "[id da pessoa (opcional)]"
---

Execute o /setup do JobFinder seguindo as regras do `CLAUDE.md`. Script primeiro: as preferências vêm do formulário (script); a IA (perfilador) só lê o currículo, aponta lacunas e escreve o currículo base.

## 0. Confirmar a pessoa

- Se `$ARGUMENTS` não estiver vazio, rode `python jf.py usar $ARGUMENTS`.
- Rode `python jf.py ativa`.
  - Se der erro (não há pessoa ativa), rode `python jf.py lista`, mostre o resultado e pergunte com quem trabalhar ou se é uma pessoa nova (para isso, use `/pessoa nova Nome`). Pare.
  - Se der certo, comece sua resposta com **"Pessoa: <nome>"**. Daqui em diante, use só a pasta que o comando mostrou (`<pasta>`).

## 1. Encontrar o currículo

Rode `python jf.py curriculo`.
- Se ele disser que não há currículo, peça para colocar o arquivo (PDF, DOCX, MD ou TXT) em `<pasta>entrada/` e pare.
- Se houver mais de um, mostre a lista e peça para deixar só o currículo certo em `<pasta>entrada/`. Depois, rode o comando de novo.
- Se der certo, o script mostra o caminho do currículo (`<curriculo>`). DOCX e PDF já saem convertidos para `curriculo.txt`. Se avisar que o PDF é uma imagem, o caminho é o próprio PDF: o perfilador lê o PDF direto.

Se `<pasta>perfil.yml` já existir, pergunte se a pessoa quer refazer o perfil do zero ou só atualizar. Para só atualizar o currículo base, pule para o passo 3.

## 2. Formulário (preferências, por script)

1. Rode `python jf.py formulario`. Se disser que o formulário já existe: se a pessoa já respondeu, siga para o item 3; se quiser recomeçar, rode `python jf.py formulario --refazer` (as respostas anteriores se perdem; confirme antes).
2. Peça para a pessoa abrir `<pasta>entrada/formulario.md`, responder, salvar e avisar. O que veio preenchido saiu do currículo ou do perfil anterior: ela deve conferir.
   - Se a pessoa preferir responder pelo chat, faça as perguntas do formulário numa única mensagem, em linguagem simples. Depois, passe as respostas para o arquivo **com as palavras dela**: só marque [X] e escreva depois dos dois-pontos. Não complete nem deduza nada que ela não disse.
3. Rode `python jf.py preferencias`.
   - Se aparecer erro, explique cada problema em linguagem simples, peça a correção (ou a resposta) e rode de novo.
   - A resposta da pergunta 8 (experiências fora do currículo) vai sozinha para `<pasta>entrada/respostas.md`.

## 3. Análise (IA)

Chame o subagente `perfilador` com: "pasta: <pasta>; etapa: analise; currículo: <curriculo>".

## 4. Perguntas (uma rodada só)

Mostre as perguntas que o perfilador devolveu numa única mensagem, numeradas e em linguagem simples. Diga que a pessoa pode responder tudo num único texto e pular o que não quiser responder.

Quando ela responder, **acrescente** ao final de `<pasta>entrada/respostas.md` (sem apagar o que já existe) um bloco com o título `## AAAA-MM-DD, setup (perguntas do perfilador)` e as respostas **com as palavras dela**, separadas pelo número de cada pergunta. Não interprete nem complete nada.

## 5. Geração (IA)

Chame o subagente `perfilador` com: "pasta: <pasta>; etapa: gerar; currículo: <curriculo>". Ele grava `curriculo-base.md` e `entrada/habilidades.yml`; nunca o `perfil.yml`.

Depois rode `python jf.py preferencias` de novo: o script junta as habilidades ao `perfil.yml`. Se der erro em `habilidades.yml`, chame o perfilador de novo (etapa `gerar`) com a mensagem de erro, no máximo 2 vezes.

Rode `python jf.py conferir-base` (trava contra invenção no currículo base, sem IA). Se apontar dado sem origem, pergunte à pessoa, uma pergunta por dado. Grave cada resposta no fim de `<pasta>entrada/respostas.md` (bloco `## AAAA-MM-DD, setup (conferência do currículo base)`, linhas `- <dado>: sim. <detalhes>` ou `- <dado>: não.`), chame o perfilador (etapa `gerar`) uma vez para refazer o currículo base e rode `conferir-base` de novo. Se a pessoa disse que não tem algo, o perfilador tira do texto.

## 6. Conferência

1. Rode `python jf.py validar`. Se aparecer ERRO, explique e corrija pelo formulário (e rode `preferencias` de novo).
2. Rode `python jf.py resumo` e mostre o resultado à pessoa.
3. Se o `validar` mostrou AVISO sobre informação importante (cargos, tipo de contrato, salário), sugira completar o formulário e rodar `python jf.py preferencias` de novo.
4. Peça à pessoa para ler `<pasta>curriculo-base.md` e apontar qualquer erro. Esse arquivo é a fonte de verdade de tudo o que vem depois.
