---
description: Prepara a candidatura a vagas boas (nota acima de 60) - currículo ajustado e mensagem (IA redator), conferência por script, confirmações com a pessoa, revisão opcional e DOCX
argument-hint: "[códigos das vagas ou \"boas\" (opcional)]"
---

Execute o /apply do JobFinder seguindo as regras do `CLAUDE.md`. A IA (redator) só escreve `corpo.md` (a parte do currículo que muda por vaga) e `mensagem.md`; preparar, montar o currículo, conferir, perguntar e gerar o DOCX é do script. **Nada é enviado**: a pessoa revisa e envia sozinha.

## 0. Confirmar a pessoa

- Rode `python jf.py ativa`. Se der erro, rode `python jf.py lista`, pergunte com quem trabalhar e pare.
- Comece sua resposta com **"Pessoa: <nome>"**. Use só a pasta que o comando mostrou (`<pasta>`).

## 1. Escolher e preparar (script + pessoa)

- `$ARGUMENTS` vazio: rode `python jf.py preparar` (vagas boas, nota acima de 60, com o código) e pergunte quais a pessoa quer. Não escolha por ela. Sem vagas boas: sugira o `/triar` e pare.
- `$ARGUMENTS` = `boas`: todas as boas (`--boas`). Com códigos: só essas.
- Rode `python jf.py preparar <código> [...]` (ou `--boas`) e anote a pasta de cada candidatura.

## 2. Escrever (IA redator, rodada 1)

Para cada candidatura, chame o agente **redator** com **pasta:** `<pasta>`, **candidatura:** o nome da pasta, **rodada:** 1. Até 5 ao mesmo tempo.

## 3. Conferir (script)

Para cada candidatura, rode `python jf.py conferir <código>`:
- **aprovado:** passo 5.
- **confirmar:** há dados sem origem. Peça para a pessoa rodar **no terminal dela** `python jf.py perguntas` (pergunta cada dado uma vez, grava a resposta e, no "não", já tira o dado dos itens de lista). Se ela preferir o chat: uma pergunta por dado, numa mensagem só, e para cada resposta `python jf.py confirmar "<dado exatamente como no conferencia.md>" sim|nao "<onde e quando>" --vaga <código>`. **Nunca invente a resposta.** Depois, `python jf.py conferir <código>` de novo.
- **reprovado:** (se houver dados para confirmar, faça isso antes) chame o **redator** com **rodada: 2** e confira de novo. **Máximo de 2 rodadas por candidatura**; se ainda reprovar, siga e avise o que ficou em `conferencia.md`.
- **incompleto:** a correção de português não rodou (motivo no arquivo). Avise a pessoa e siga.

## 4. Revisão de sentido (IA revisor, opcional)

Desligada: **não ofereça**. Só se a pessoa pedir, chame o **revisor** com a pasta e a candidatura e grave o parecer, sem mudar nada, em `candidaturas/<candidatura>/revisao.md`. Parecer "corrigir" com rodada sobrando: redator rodada 2 com os pontos do revisor, e conferir de novo.

## 5. DOCX e fim (script)

Rode `python jf.py docx <código>` para cada candidatura aprovada (se avisar que o texto mudou, confira antes). Depois rode `python jf.py guia` e mostre à pessoa onde estão `curriculo.docx` e `mensagem.md`, os avisos que ficaram e o próximo passo. **A pessoa confere e envia sozinha.**
