---
description: Monta o perfil da pessoa ativa. Lê o currículo, faz as perguntas e gera perfil.yml e curriculo-base.md
argument-hint: "[id da pessoa (opcional)]"
---

Execute o /setup do JobFinder seguindo as regras do `CLAUDE.md`. **Quem conduz é o script:** `python jf.py guia` diz o próximo passo e `python jf.py perguntas` faz as perguntas à pessoa. Você só chama o perfilador (IA) quando o guia pedir.

## 0. Confirmar a pessoa

- Se `$ARGUMENTS` não estiver vazio, rode `python jf.py usar $ARGUMENTS`.
- Rode `python jf.py guia`. Se der erro (não há pessoa ativa), rode `python jf.py lista`, pergunte com quem trabalhar (pessoa nova: `/pessoa nova Nome`) e pare.
- Comece sua resposta com **"Pessoa: <nome>"**. Use só a pasta dessa pessoa (`<pasta>`).

Se o guia não pedir mais nada do setup mas a pessoa quiser **atualizar o currículo base** (contou coisas novas nas perguntas sobre as vagas ou nas confirmações), chame o `perfilador` (etapa `gerar`) e depois rode `python jf.py preferencias` e `python jf.py conferir-base`.

## 1. Siga o guia

Repita até o guia não pedir mais nada do setup (ele passa a falar de vagas):

- **[você] ou [script]:** mostre o passo à pessoa. Passos de script você pode rodar (`curriculo`, `formulario`, `conferir-base`). Se um comando der erro, explique em linguagem simples.
  - Formulário: a pessoa abre `<pasta>entrada/formulario.md`, responde, salva e avisa; depois rode `python jf.py preferencias`. Se ela preferir responder pelo chat, passe as respostas para o arquivo **com as palavras dela** (só marque [X] e escreva depois dos dois-pontos; nada deduzido).
- **Perguntas (`python jf.py perguntas`):** peça para a pessoa rodar o comando **no terminal dela** (ele pergunta uma por uma e grava cada resposta na hora). Você não consegue rodá-lo: ele espera a pessoa digitar. Se ela preferir o chat: perguntas do perfilador → mostre as de `<pasta>entrada/analise.md` (seção Perguntas) e acrescente as respostas, **com as palavras dela**, no fim de `<pasta>entrada/respostas.md`, num bloco `## AAAA-MM-DD, setup (perguntas do perfilador)` com uma linha `N. <resposta>` por pergunta respondida (nunca copie a pergunta); dados sem origem → `python jf.py confirmar "<dado>" sim|nao "<detalhes>"`. Nunca invente uma resposta.
- **[IA] o perfilador lê o currículo:** rode `python jf.py curriculo` para saber o caminho (`<curriculo>`; PDF de imagem: o próprio PDF) e chame o subagente `perfilador` com "pasta: <pasta>; etapa: analise; currículo: <curriculo>".
- **[IA] o perfilador escreve (ou refaz) o currículo base:** chame o `perfilador` com "pasta: <pasta>; etapa: gerar; currículo: <curriculo>". Depois rode `python jf.py preferencias` (junta as habilidades ao `perfil.yml`; se der erro em `habilidades.yml`, chame o perfilador de novo com o erro, no máximo 2 vezes) e `python jf.py conferir-base`.

## 2. Fim

1. Rode `python jf.py validar` e `python jf.py resumo` e mostre o resultado. ERRO: explique e corrija pelo formulário (e `preferencias` de novo). AVISO sobre cargos, contrato ou salário: sugira completar o formulário.
2. Peça à pessoa para ler `<pasta>curriculo-base.md` e apontar qualquer erro: ele é a fonte de verdade de tudo o que vem depois.
