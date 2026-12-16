---
description: Prepara a candidatura a vagas A ou B - currículo ajustado e mensagem (IA redator), conferência por script, confirmações com a pessoa, revisão opcional e DOCX
argument-hint: "[códigos das vagas ou \"ab\" (opcional)]"
---

Execute o /apply do JobFinder seguindo as regras do `CLAUDE.md`. Script primeiro: a IA (redator) só escreve `corpo.md` (a parte do currículo que muda por vaga) e `mensagem.md`; quem prepara, monta o `curriculo.md` com as partes fixas (nome, contato, Formação, Idiomas), confere e gera o DOCX é o script. **Nada é enviado**: a pessoa revisa e envia sozinha.

## 0. Confirmar a pessoa

- Rode `python jf.py ativa`. Se der erro, rode `python jf.py lista`, pergunte com quem trabalhar e pare.
- Comece sua resposta com **"Pessoa: <nome>"**. Daqui em diante, use só a pasta que o comando mostrou (`<pasta>`).

## 1. Escolher as vagas (script + pessoa)

- Se `$ARGUMENTS` estiver vazio, rode `python jf.py preparar` (mostra as vagas A e B com o código) e pergunte quais a pessoa quer. Não escolha por ela.
- Se `$ARGUMENTS` for `ab`, use todas as A e B (`python jf.py preparar --ab`).
- Se não houver vagas A ou B, diga isso e sugira o `/triar`. Pare.

## 2. Preparar (script)

Rode `python jf.py preparar <código> [<código> ...]` (ou `--ab`). Anote a pasta de cada candidatura que o comando mostrar (`candidaturas/<candidatura>/`).

## 3. Escrever (IA redator, rodada 1)

Para cada candidatura, chame o agente **redator** com:
- **pasta:** `<pasta>`
- **candidatura:** o nome da pasta da candidatura
- **rodada:** 1

Até 5 redatores ao mesmo tempo (cada um grava só na pasta da própria candidatura).

## 4. Conferir (script)

Para cada candidatura, rode `python jf.py conferir <código>` e leia `candidaturas/<candidatura>/conferencia.md`. O script já corrige sozinho os erros de acento com uma só correção possível (aparecem nos avisos); o redator só volta para o que o script não resolve. A situação pode ser:

- **aprovado:** siga para o passo 6.
- **confirmar:** há dados sem origem. Faça o passo 5 antes de qualquer correção.
- **reprovado:** se também houver itens para confirmar, faça o passo 5 primeiro. Depois, chame o **redator** com **rodada: 2** e rode `python jf.py conferir` de novo.
- **incompleto:** o corretor de português não rodou (o motivo está no arquivo). Avise a pessoa e siga, deixando isso anotado.

**Máximo de 2 rodadas do redator por candidatura.** Se depois da rodada 2 ainda estiver reprovado, siga para o passo 6 e avise a pessoa do que ficou pendente (está em `conferencia.md`).

## 5. Confirmações com a pessoa (agente principal)

Junte os itens "Confirmar com a pessoa" de todas as candidaturas e faça **uma pergunta por dado**, numa mensagem só, em linguagem simples. Exemplo: "O currículo para a vaga de Estágio Administrativo (Empresa X) diz que você usou SAP. Isso está certo? Onde e quando?"

- **Nunca invente a resposta.** Espere a pessoa responder.
- Para cada resposta, rode na hora: `python jf.py confirmar "<dado exatamente como no conferencia.md>" sim|nao "<onde e quando, nas palavras da pessoa>" --vaga <código>`.
- Depois das respostas, rode `python jf.py conferir <código>` de novo. Dado confirmado passa. Dado não confirmado: o `confirmar` já tira o dado dos itens curtos de lista do `corpo.md` (ex.: "- SAP" ou "- Excel, Word, SAP"); se ele ainda aparecer numa frase ou na mensagem, a conferência reprova e aí, sim, chame o redator (rodada 2).

## 6. Revisão de sentido (IA revisor, opcional)

Desligada por padrão: **não ofereça**. Só se a pessoa pedir a revisão, chame o agente **revisor** com a pasta e a candidatura. Ele só aponta exageros e mudanças de sentido. Grave a resposta dele, sem mudar nada, em `candidaturas/<candidatura>/revisao.md` (com a data). Se o parecer for "corrigir" e ainda houver rodada do redator disponível, chame o redator na rodada 2 passando os pontos do revisor, e rode `jf.py conferir` de novo.

## 7. DOCX (script)

Rode `python jf.py docx <código>`. Se o comando avisar que o texto mudou depois da conferência, rode `python jf.py conferir <código>` antes.

## 8. Fim

Para cada candidatura, mostre à pessoa:
- a vaga (cargo, empresa, link) e a situação da conferência;
- onde estão `curriculo.docx` e `mensagem.md` (`<pasta>candidaturas/<candidatura>/`);
- avisos que ficaram (ex.: empresa sem nome, alertas da vaga, pendências da conferência).

Lembre: **a pessoa confere os arquivos e envia sozinha.** Se ela contou algo novo nas confirmações que deveria entrar no currículo base, sugira rodar o perfilador (etapa gerar) depois.
