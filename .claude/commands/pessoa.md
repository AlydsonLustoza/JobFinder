---
description: Lista, cadastra ou troca a pessoa com quem o JobFinder está trabalhando
argument-hint: "[nova <Nome Completo> | <id>]"
---

Gerencie as pessoas do JobFinder com o script `jf.py`. Mostre sempre a saída do script à pessoa.

Argumentos recebidos: `$ARGUMENTS`

- **Vazio:** rode `python jf.py lista`. Explique que a seta (→) marca a pessoa ativa, e que é possível trocar com `/pessoa <id>` ou cadastrar com `/pessoa nova Nome Completo`.
- **Começa com "nova" ou "novo":** rode `python jf.py novo "<resto do texto>"`. Depois, explique o próximo passo: colocar o currículo (PDF, DOCX, MD ou TXT) na pasta `entrada/` que o script mostrou e rodar `/setup` (que gera o formulário de preferências e chama o perfilador).
- **Qualquer outro texto:** rode `python jf.py usar <texto>` e depois `python jf.py ativa`. Diga com quem você está trabalhando agora e rode `python jf.py guia` para mostrar o próximo passo dessa pessoa.

Se o script avisar que já existe alguém com o mesmo nome, pergunte se é a mesma pessoa. Se for, apague a pasta recém-criada só depois que o usuário confirmar, e use `/pessoa <id antigo>`.

Ao trocar de pessoa, não use nada que você viu da pessoa anterior nesta conversa.
