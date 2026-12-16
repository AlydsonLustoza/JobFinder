# Plano v4: sistema de busca de emprego (scripts primeiro, IA só onde for preciso, várias pessoas)

Objetivo: cada pessoa envia o currículo e responde algumas perguntas. O sistema busca vagas e gera uma versão do currículo ajustada para cada vaga. O envio das candidaturas é sempre manual.

O sistema atende várias pessoas, cada uma com a própria escolaridade, os próprios cargos desejados e os próprios filtros (tipo de contrato, modalidade, nível, idiomas, salário). Nenhum filtro é fixo: todos vêm do `perfil.yml` de cada pessoa. O primeiro perfil previsto foi: CLT, 100% remoto, ensino médio, sem língua estrangeira.

**Mudança da v3 para a v4:** a IA passa a ser usada só quando é estritamente necessária (entender texto livre ou escrever). Tudo o que é regra fixa, conta, cópia de dados ou organização de arquivos vai para scripts Python, que dão sempre o mesmo resultado, não gastam tokens e podem rodar sozinhos (ex.: busca diária agendada). Os agentes "buscador" e "triador" deixam de existir como agentes de IA.

## 0. Situação atual (atualizada em 2026-12-15)

**Fases 1 (Base) e 2 (Busca) concluídas em 2026-12-15. Fases 3 (leitura e nota) e 4 (candidatura) implementadas em 2026-12-15, faltando as conferências manuais.**

| Fase | Pronto | Falta |
|---|---|---|
| 1. Base | **concluída.** `jf.py` `novo`, `lista`, `usar`, `ativa`, `curriculo` (DOCX, PDF, MD, TXT), `formulario`, `preferencias`, `validar`, `resumo`; `/pessoa`, `/setup` e o agente perfilador (testado de verdade); teste com 2 pessoas fictícias de perfis diferentes | — |
| 2. Busca | **concluída.** `jf.py buscar` (Gupy e 99jobs, histórico de 60 dias, descrição das vagas da 99jobs que passam nos filtros), `jf.py filtrar` (seção 9), `jf.py link` (link colado); `vagas.csv` com coluna Alertas, `descartadas.csv`, `candidatas.json`; conferência manual de 20 vagas (10 de cada pessoa fictícia) feita pelo usuário | — |
| 3. Leitura e nota | agente leitor-vagas (Sonnet), `jf.py triar`, `jf.py nota`, `jf.py responder`, `/triar`; regras da nota (seção 10) com testes | conferência manual das vagas A e B (meta: 80% certas, nenhum golpe) |
| 4. Candidatura | `jf.py preparar`, `conferir` (trava contra invenção + LanguageTool local), `confirmar`, `docx`; agentes redator (Opus) e revisor (Sonnet, opcional); `/apply`; teste dos scripts com uma vaga da pessoa fictícia | teste do redator e do revisor de verdade (`/apply`) com 2 vagas A ou B; conferência manual dos 10 primeiros currículos |
| 5. Rotina | — | `pendentes`, `/interview`, `/followup`, busca diária agendada |
| 6. Login | — | a decidir (seção 12) |

**Código e ferramentas**
- Pacote `src/jobfinder/` em camadas (domínio, serviços, infra), seguindo os padrões de código do `CLAUDE.md`.
- Checagens: ruff e mypy (estrito) sem avisos; 428 testes com pytest, cobertura de 98%; bandit e pip-audit sem problemas.
- Busca com filtro de modalidade (2026-12-15): quando a pessoa não aceita todas as modalidades, o robô pede ao próprio site só as vagas dessas modalidades (Gupy: `workplaceTypes[]`; 99jobs: `search[acting_mode][]`). Motivo: no teste com a primeira pessoa real (só remoto), a primeira página de cada cargo vinha quase toda presencial. Na mesma data, a pedido do usuário, o robô passou a ler até 3 páginas por termo. Juntar cargo e "home office" foi testado e abandonado: a Gupy exige todas as palavras no título, e com o filtro remoto isso só reduz o resultado; termos curtos ("atendente") trazem mais vagas.
- Ambiente com `uv` (`.venv` e `uv.lock`). Java Temurin 21 e LanguageTool 6.8 instalados; o pacote `language-tool-python` entrou nas dependências na fase 4.
- **Git e GitHub:** repositório privado `AlydsonLustoza/JobFinder`, branch `main`, primeiro commit enviado em 2026-12-15. O `pre-commit` roda as checagens antes de cada commit. A pasta `pessoas/` nunca vai para o git.

**Pessoas (todas fictícias, só para teste):**
- `teste-ficticio`: ensino médio, Recife, CLT remoto ou presencial, atendente e auxiliar administrativo. Currículo em MD. Busca com filtro em 2026-12-15: 77 vagas (36 Gupy, 41 99jobs) → 1 boa (remota), 2 para conferir (bairro no título, sem cidade), 84 descartadas (82 por cidade, 2 delas pela cidade escrita no título) e 10 repetidas.
- `teste-universitaria`: faculdade em andamento, São Paulo, estágio híbrido ou presencial, administração e RH, inglês intermediário. Currículo em PDF. Busca com filtro em 2026-12-15: 37 vagas → 5 boas (estágio em São Paulo), 3 para conferir (Santos/SP no texto, empresa confidencial, híbrido no texto), 29 descartadas (27 por cidade, 6 antigas ou encerradas).

**Teste da fase 1 (2026-12-15):** as duas passaram pelo `/setup` completo (currículo → formulário → `preferencias` → perfilador análise → perguntas → perfilador geração → `preferencias` → `validar`). Resultado: os dois `perfil.yml` passam no `validar` sem erros nem avisos; nenhum dado de uma pessoa aparece na pasta da outra; o perfilador não mexeu no `perfil.yml` (só as três listas de habilidades mudaram, pelo script); perguntas puladas viraram pendência e o que a pessoa disse não saber foi para `requisitos_que_nao_tem`. **Achado:** o perfilador acrescentou uma palavra sem origem ("voluntária") num cargo e avisou; foi removida à mão. Isso confirma a necessidade da trava do `jf.py conferir` (seção 8.2), que também deve conferir o `curriculo-base.md` gerado pelo perfilador.

**Ajustes temporários (desfazer antes de usar com pessoas reais)**
- Limite de uma busca por dia desligado (`[tool.jobfinder] limite_diario = false` no `pyproject.toml`).

**Decisões da fase 2 (usuário, 2026-12-15)**
- **Descrição da 99jobs:** o `buscar` abre a página só das vagas novas da 99jobs que já passaram nos filtros que não precisam de texto (cidade, cargo, palavra no título); no máximo 20 por rodada, pausa de 5 s, cada página lida uma vez. As vagas em subdomínios de empresas (ex.: `vagasempresa.99jobs.com`) montam a página por endereços internos, que o robô não usa: ficam como "verificar".
- **Link colado:** o `jf.py link` lê a página de **qualquer site cujo robots.txt deixe**, inclusive InfoJobs e Indeed (cujos termos proíbem robôs). É uma página só, aberta a pedido da pessoa. Recusa endereço IP e rede interna.
- **Alertas por e-mail:** não serão feitos (decisão de 2026-12-15). Nas plataformas sem robô, a entrada de vagas é só o link colado.

**Achados da fase 2:** a palavra "captcha" dentro de um `<script>` (a 99jobs carrega o reCAPTCHA em toda página) causava falso bloqueio: agora só o texto visível conta. "Compra do kit" aparecia como benefício ("ajuda na compra do kit escolar"): frases sobre kit viraram alerta, não descarte. Na conferência das vagas da `teste-universitaria`, o usuário apontou empresa "Confidencial", cidade (o campo dizia São Paulo, o texto dizia Santos/SP) e modalidade (o campo dizia presencial, o texto dizia híbrido): as três viraram regras de alerta, e a cidade passou a ser comparada com a UF. Depois, o usuário apontou vagas com o local só no título ("filial presidente prude viii", "| Campos do Jordão - SP"): com autorização dele, a lista oficial de municípios do IBGE (5.571, nome, UF e região imediata) foi baixada uma vez e guardada no projeto, ordenada por estado (nome por extenso) e cidade, sem contar acentos, e o script passou a reconhecer o município no título. A busca da Gupy traz vagas do país inteiro, por isso a maioria sai pelo filtro de cidade (buscar pela cidade fica como melhoria possível).

**Decisões em aberto:** buscar na Gupy pela cidade da pessoa; login por pessoa (seção 12).

**Conferência da fase 2 (2026-12-15):** o usuário conferiu a amostra de 20 vagas (`vagas/conferencia-filtro.csv` de cada pessoa fictícia). Os erros apontados (empresa confidencial, cidade e UF, modalidade no texto, local só no título) foram corrigidos com regras do script, descritas acima e na seção 9.

**Decisões da fase 3 (usuário, 2026-12-15)**
- **Requisitos incertos:** todos (obrigatórios e desejáveis) deixam a vaga em "perguntar", sem nota, até a pessoa responder.
- **Requisito obrigatório que a pessoa não tem:** só baixa a nota (pesa no item requisitos) e vira alerta; a vaga não é descartada.
- **Modelo do leitor-vagas:** Sonnet.

**Como a fase 3 ficou**
- `jf.py triar` aplica os filtros e grava o texto de cada vaga ainda não lida em `vagas/avaliacao/entrada/<vaga>.md` (a descrição vai marcada como dado externo, para a IA não seguir instruções escritas na vaga); mostra lotes de 10.
- O leitor-vagas grava `vagas/avaliacao/<vaga>.json`; o script confere o formato e ignora (com aviso) o que estiver errado.
- `jf.py nota` (e também `filtrar`, `buscar` e `link`) junta a leitura da IA aos filtros, soma a nota, grava a letra e o status em `vagas.csv` e as perguntas em `vagas/perguntas.md`.
- Exigências que só aparecem no texto (escolaridade, idioma, nível acima do perfil; contrato ou modalidade não aceitos) descartam pelo script; golpe sutil apontado pela IA vira alerta.
- `jf.py responder "<requisito>" sim|nao "<detalhes>"` grava a resposta em `entrada/respostas.md` (vale como origem para o currículo) e em `entrada/requisitos.yml` (sim/não, lido pelo script e pelo leitor-vagas). A nota é refeita sem chamar a IA.
- Achado nos testes: bolsa de estágio ("bolsa-auxílio de R$ ...") não contava como salário; corrigido.

**Teste da fase 3 com as pessoas fictícias (2026-12-15, leitor-vagas no Sonnet)**
- `teste-ficticio`: 1 vaga lida ("Assistente de Atendimento Societário"); a IA viu que a vaga exige faculdade em andamento e o script a descartou ("pede faculdade em andamento (a pessoa tem ensino médio completo)"). As outras 2 vagas boas não têm descrição e ficam "verificar".
- `teste-universitaria`: 8 vagas lidas → as 8 em "perguntar", com 14 perguntas (ex.: Comunicação verbal e escrita, Atenção aos detalhes, Proatividade, Power BI, CRM, Protheus, comércio exterior). Sem as soft skills, seriam 3 A, 1 B e 4 "perguntar".
- **Decisão do usuário (2026-12-15): as soft skills (proatividade, comunicação, atenção aos detalhes, vontade de aprender etc.) continuam como requisitos**: contam na nota e, se incertas, viram pergunta. Uma regra do script que as removia foi desfeita.
- **Decisão do usuário (2026-12-16): soft skill não precisa de comprovação.** Se a vaga pede, conta como "tem" na nota (não vira pergunta) e pode entrar no currículo, sem exemplo inventado. Só fica de fora se a pessoa disse que não tem. O leitor-vagas marca `comportamento: true`; o script também reconhece uma lista fixa (`COMPORTAMENTOS` em `dominio/nota.py`) para avaliações antigas. A conferência aceita essas soft skills como origem, e um "sim" mais novo em `respostas.md` desfaz um "não" anterior sobre o mesmo item.
- **Decisão do usuário (2026-12-16): vaga "remota" que pede presença não é 100% remota.** O filtro (`ida_presencial` em `dominio/filtros.py`) procura no título e na descrição: ida presencial, suporte presencial, carro/veículo próprio, técnico de campo, field service, visitas técnicas ou a clientes, disponibilidade para viagens. Achou → a vaga conta como híbrida (sai para quem só aceita remoto; para quem aceita híbrido, vira alerta e a cidade passa a valer). O leitor-vagas também marca `exige.modalidade = hibrido` nesses casos, e a nota descarta a vaga que o site diz remota quando o texto mostra outra modalidade não aceita. Caso que motivou: Técnico de Atendimento Jr (Spread, Campos dos Goytacazes), "home office" com carro próprio e ida presencial.
- **Decisões do usuário (2026-12-16): vaga exclusiva para PcD e limite C.** (1) O formulário ganhou a pergunta 12 ("Você é pessoa com deficiência (PcD)?", campo `pcd` do perfil: true, false ou null). Vaga exclusiva para PcD ("exclusiva para PcD", "exclusiva profissionais com deficiência" no título ou na descrição) é descartada pelo filtro para quem respondeu "não"; sem resposta, vira alerta. Vaga afirmativa (aceita PcD, mas não é exclusiva) continua só com alerta. (2) Na nota, se a pessoa não tem metade ou mais dos requisitos obrigatórios, a letra fica no máximo C, com o alerta "não tem X de Y requisitos obrigatórios". Caso que motivou: no teste com uma pessoa real, a Contajá ficou com B sem 5 requisitos obrigatórios, e a vaga exclusiva PcD da Vivo Diversidade ficou com B.
- **Correção (2026-12-16):** "de forma remota ou presencialmente" (uma tarefa) não é mais lida como modalidade: no texto, "forma" só vale como "forma de trabalho". E a nota descarta a vaga quando a leitura da IA confirma a modalidade do site e ela não é aceita (o filtro tinha deixado passar por dúvida no texto). Caso: Assistente Administrativo da Brasil Terrenos em São Leopoldo-RS, presencial, que passou para a pessoa do teste real (só remoto).
- **Teste com uma pessoa real encerrado (2026-12-16): o usuário considerou o teste uma falha.** Resultado final: 1 B, 3 C e 1 D, com poucas vagas remotas recentes para o perfil (muitas vagas da busca tinham mais de 30 dias ou eram presenciais). Foi gerado à mão, com o leiaute do projeto, um currículo geral em Word só com o currículo base e as respostas (conferido pela trava contra invenção e pelo LanguageTool local). Fica em aberto entender por que tão poucas vagas serviram antes do próximo teste real.
- **Correção (2026-12-16), `jf.py link` em página sem dados organizados:** o título "Cargo na empresa Empresa | 99jobs.com" agora vira cargo e empresa (antes ficava tudo no cargo e a empresa vazia), e o filtro reconhece "trabalhar/trabalham em home office" como modalidade remota. Caso: Atendimento Publicitário (Agência B.cicleta), que aparecia com "empresa não informada" e "modalidade não informada".
- **Outros achados e correções:** o conflito de modalidade aparecia duas vezes (filtro e IA): agora aparece uma. A instrução sobre curso específico (ex.: "cursando Psicologia" para quem cursa Administração) foi esclarecida: é "não tem", com origem no currículo; ainda não foi testada de novo.

**Como a fase 4 ficou (2026-12-15)**
- `jf.py preparar` (sem nada) mostra as vagas A e B com o código de cada uma; `jf.py preparar <código>` (ou `--ab`) cria `candidaturas/<empresa>-<cargo>-<código>/` com `vaga.md` (para o redator; descrição marcada como dado externo) e `vaga.json` (para os scripts: empresa, cargo curto, palavras-chave, requisitos). Vaga sem nota A ou B só com `--forcar`. Preparar de novo nunca apaga o que o redator escreveu.
- Palavra-chave principal = o primeiro requisito obrigatório que a pessoa tem (ou o primeiro desejável). O currículo precisa citá-la; palavras de nível não contam ("Excel básico" está citado em "Excel intermediário", porque o nível é sempre o da pessoa).
- `jf.py conferir <código>` grava `conferencia.md` com a situação: **aprovado**, **confirmar** (dado sem origem: pergunta à pessoa), **reprovado** ou **incompleto** (o corretor não rodou). Reprovam: algo que a pessoa disse não ter; mensagem sem a empresa ou sem o cargo; falta a palavra-chave principal; erro de português (ortografia, gramática, pontuação). Sugestões de estilo do LanguageTool só avisam.
- **Trava contra invenção:** confere números e datas, e-mails e sites, e palavras com cara de nome (maiúscula ou sigla) contra o currículo base, as respostas e o formulário (contato, escolaridade, idiomas). Aceita variações da mesma palavra ("organizei" e "organização"); palavras vizinhas sem origem viram um dado só ("Power BI"). Respostas "não" (`- X: não.`) e `requisitos_que_nao_tem` não valem como origem: reprovam se aparecerem. Requisito incerto da vaga que aparece no texto vira pergunta. Empresa e cargo da vaga só são aceitos na seção "Objetivo" do currículo e na mensagem.
- `jf.py confirmar "<dado>" sim|nao "<detalhes>" --vaga <código>` grava a resposta em `respostas.md` (rodada "confirmação de dado do currículo"). Sim: o dado passa a ter origem. Não: o dado reprova até sair do texto.
- `jf.py docx <código>` gera `curriculo.docx` (A4, Times New Roman, margens de 1,5 cm) a partir do `curriculo.md`. Avisa, sem impedir, se o texto não foi aprovado ou mudou depois da conferência (a conferência guarda uma assinatura dos dois textos).
- **Decisões do usuário (2026-12-15), depois da primeira versão:** o currículo **não tem limite de páginas** (a checagem de 1 página e a estimativa de tamanho saíram); a fonte padrão do DOCX é **Times New Roman** (corpo 11, títulos 13, nome 16); **nível igual ou maior atende ao pedido**: os níveis são básico/noções < intermediário/médio < avançado < fluente/especialista, e quem tem um nível tem o requisito em qualquer nível igual ou menor ("Excel intermediário" atende "Excel básico" e "Conhecimento em Excel"); quem disse não ter um nível também não tem os acima dele. A regra vale no script (`Saberes`, em `dominio/nota.py`), na instrução do leitor-vagas e na palavra-chave da conferência.
- **LanguageTool:** só local (`pt-BR`), nunca o serviço online; se o Java não estiver no PATH, usa o `JAVA_HOME`; não baixa nada durante a conferência. "Erros de ortografia" em nomes que existem nas origens (ex.: PROCV, nomes de empresas) são ignorados.
- Agentes: **redator** (Opus; Read e Write; só `curriculo.md` e `mensagem.md`; rodada 2 corrige só o que o `conferencia.md` aponta) e **revisor** (Sonnet; só Read; aponta exagero e mudança de sentido; o agente principal grava `revisao.md`). `/apply` junta tudo: escolha das vagas, preparar, redator (até 5 ao mesmo tempo), conferir, confirmações, rodada 2 (máximo de 2 rodadas), revisor opcional, DOCX.

**Teste da fase 4 (2026-12-15, só os scripts):** as duas pessoas fictícias ainda não têm vagas A ou B (todas esperam respostas da fase 3), então o teste usou `--forcar` numa vaga "perguntar" da `teste-universitaria` (Estágio em administração, Grupo Yamaha Brasil). O texto do redator foi escrito à mão seguindo as regras do agente (o agente novo só fica disponível numa nova sessão do Claude Code). Resultado: currículo fiel ao currículo base → nenhum falso alarme na trava, aprovado; com dados inventados → pegou a empresa inventada, o Power BI (requisito incerto), "rotinas de RH" (que a pessoa disse não ter) e um erro de concordância na mensagem. O DOCX abriu certo no Word.
- **Limites conhecidos da trava:** confere se cada data e nome existe nas origens, não o contexto (um ano que existe no currículo base, usado num lugar errado, passa); palavras comuns em minúsculas (ex.: um cargo inventado com palavras que já existem no currículo) também passam. Isso fica para o revisor (IA) e para a conferência manual.
- **Ainda não feito:** a conferência do próprio `curriculo-base.md` gerado pelo perfilador contra o currículo original (seção 8.2) pode reaproveitar a mesma trava; fica para a fase 5 ou antes, se o usuário quiser.

**Teste completo das fases 3 e 4 (2026-12-15, com os agentes de IA), pedido pelo usuário:**
- **teste-universitaria:** 14 perguntas da fase 3 respondidas pelo agente principal no lugar da pessoa (respostas fictícias, marcadas assim no `respostas.md`). A nota passou de 0 A/B para 3 A e 4 B. A pedido do usuário, **todas** as vagas A e B viraram candidatura (`preparar --ab`): 7 (Rede Decisão, Geração D - Dexco, 3 da MLR Advogados, Grupo Yamaha Brasil, e um estágio em RH de empresa "Confidencial").
- **teste-ficticio:** a busca não trouxe vaga de Recife (a Gupy traz vagas do país todo; 100 saíram pela cidade). Uma busca de teste "atendente recife" (fora de `pessoas/`) achou vagas, e 5 links foram colados pelo `jf.py link`: 2 descartadas (comissão; publicada há mais de 30 dias), 3 lidas pelo leitor-vagas; 8 perguntas respondidas → 3 B. Candidaturas: as 3 (Localiza&Co, San Paolo Gelato, McDonald's).
- **Redator (até 5 ao mesmo tempo, 10 candidaturas):** nenhum dado inventado; deixou de fora o que a pessoa disse não ter (rotinas de RH, CNH, PowerPoint, preparo de alimentos) e usou as respostas novas.
- **Achados corrigidos no caminho:** (1) a trava tratava palavra comum no começo da frase como dado sem origem ("Essas", "Assumiu"): pronomes entraram na lista de palavras comuns, e verbo no começo da frase (seguido de palavra minúscula) deixou de contar como nome; ferramentas e empresas no começo da linha continuam conferidas; (2) o cargo vinha em caixa alta do título ("ATENDENTE") para a mensagem: agora vira escrita normal, com siglas mantidas ("Auxiliar de RH"); (3) o redator, na rodada 2, passou a ler também o `revisao.md`.
- **Resultado:** `conferir` aprovou 9 de 10 de primeira (depois da correção 1); a da vaga "Confidencial" foi reprovada por pontuação na despedida ("Obrigada pela atenção." antes da assinatura) → rodada 2 do redator corrigiu, aprovada. O revisor aprovou 9 e pediu correção na mensagem da Dexco (genérica, sem ligar a experiência à vaga de RH) → rodada 2 do redator só com o parecer do revisor, aprovada. As 10 têm `curriculo.docx` (Times New Roman).
- **Observado:** o redator usou o nível real da pessoa ("Excel intermediário" onde a vaga pedia "Excel básico"), e o `conferir` aceitou pela regra de nível; na vaga "Confidencial" a mensagem diz "a empresa" e o `conferir` avisa para a pessoa descobrir quem contrata.
- **Não exercitado com dado real:** o caminho "confirmar" (`jf.py confirmar`) com um dado sem origem verdadeiro, porque o redator não inventou nada; já estava coberto pelos testes automáticos e pelo teste com dados inventados acima.

**Depois do teste (decisão do usuário em 2026-12-15):** vaga de empresa confidencial ou sigilosa, ou com "confidencial" no título, passa a ser **descartada** pelo filtro (antes era só alerta). Com isso, a vaga de RH "Confidencial" da `teste-universitaria` saiu da lista (3 A e 3 B); a pasta da candidatura dela ficou, só como registro do teste.

**Próximo passo sugerido:** o usuário conferir à mão os 4 currículos e mensagens gerados (pastas `candidaturas/` das pessoas fictícias) e a conferência manual das vagas A e B da fase 3.

## 1. Princípio: script primeiro, IA só onde for preciso

Use **script** quando a tarefa:
- segue uma regra que dá para escrever (filtro, conta, data, comparação de número ou palavra);
- lê dados já organizados (API, campo de formulário, YAML, CSV);
- organiza arquivos, pastas e formatos (PDF/DOCX para texto, Markdown para DOCX).

Use **IA** só quando a tarefa:
- precisa entender texto livre (currículo, descrição da vaga);
- precisa escrever texto novo (currículo ajustado, mensagem, follow-up, preparação para entrevista);
- precisa de julgamento que não cabe em regra (ex.: "esse cargo combina com a experiência da pessoa?").

Regra de ouro: a IA devolve **dados simples** (sim/não, listas, classificações) sempre que possível, e o script faz as contas e grava os arquivos finais. Assim a IA nunca decide a nota sozinha nem escreve em arquivos compartilhados.

## 2. Fluxo completo

```
[0] jf.py novo "Nome"         (script) cria pessoas/<id>/ e deixa a pessoa ativa
        │
[1] Pessoa coloca o currículo em pessoas/<id>/entrada/  (PDF, DOCX, MD ou TXT)
        │
[2] jf.py curriculo           (script) converte PDF/DOCX em texto
    jf.py formulario          (script) gera o formulário fixo de perguntas
    Pessoa responde o formulário
    jf.py preferencias        (script) grava o perfil.yml a partir do formulário
                                   (pergunta 8, texto livre, vai para respostas.md)
    /setup → perfilador       (IA) lê currículo + perfil + respostas, aponta lacunas;
                                   a pessoa responde (respostas.md); grava
                                   curriculo-base.md e entrada/habilidades.yml
    jf.py preferencias        (script) de novo: junta as habilidades ao perfil.yml
    jf.py validar             (script) confere o perfil.yml
        │
[3] jf.py buscar              (script) busca nas fontes que permitem robô
                                   → vagas/bruto/<fonte>.json
    jf.py link <endereço>     (script) vaga achada pela pessoa em qualquer site
    jf.py filtrar             (script) deduplica e aplica os filtros objetivos
                                   → vagas/candidatas.json + descartadas.csv
    /triar → leitor de vagas  (IA) só para as candidatas: extrai requisitos,
                                   classifica tem / não tem / incerto, julga o cargo
                                   → vagas/avaliacao/<vaga>.json
    jf.py nota                (script) soma a nota A–D, agrupa perguntas
                                   → vagas.csv + perguntas.md
        │
[3b] Requisitos incertos → o agente principal pergunta (uma rodada, agrupada)
     → respostas.md → perfilador atualiza → jf.py nota reavalia só as "perguntar"
        │
[4] Pessoa escolhe as vagas (ou "todas A e B")
        │
[5] jf.py preparar <vaga>     (script) cria a pasta da candidatura e o vaga.md
    /apply → redator          (IA) escreve curriculo.md e mensagem.md
    jf.py conferir <vaga>     (script) trava contra invenção e checagens fixas
    revisor                   (IA, opcional) só o que o script não pega
    jf.py docx <vaga>         (script) gera curriculo.docx
        │
[6] Pessoa revisa e envia. jf.py pendentes (script) lista o que precisa de
    follow-up; /followup e /interview (IA) escrevem os textos.
```

Todos os comandos trabalham com a pessoa ativa (seção 4.1). Os caminhos são relativos a `pessoas/<id>/`.

## 3. Divisão entre script e IA, etapa por etapa

| Etapa | Script (sem IA) | IA |
|---|---|---|
| Pessoas e pastas | cadastrar, listar, trocar, mostrar a pessoa ativa | nada |
| Setup | converter PDF/DOCX em texto; gerar e ler o formulário fixo; gravar as preferências no `perfil.yml`; validar | ler o currículo, apontar lacunas, escrever o `curriculo-base.md` e as listas de habilidades |
| Busca | robôs nas plataformas que não proíbem robô (Gupy e 99jobs; nenhuma tem API pública); link colado; registrar URL e data de coleta | nada |
| Triagem | deduplicar; descartar por data, palavras eliminatórias, cargos descartados, salário numérico, contrato e modalidade (quando vêm em campo próprio), sinais óbvios de golpe; somar a nota; agrupar perguntas; gravar os CSVs | extrair requisitos do texto livre; classificar tem / não tem / incerto; julgar compatibilidade do cargo; marcar "remoto" ambíguo |
| Candidatura | criar pasta e `vaga.md`; conferir empresa e cargo na mensagem, palavras-chave; **checar se toda data, empresa e ferramenta do texto existe no currículo base**; gerar o DOCX | escrever currículo e mensagem; revisão opcional de sentido (exageros) |
| Acompanhamento | atualizar `acompanhamento.md`; listar candidaturas sem resposta há mais de X dias; agendar a busca diária no Agendador de Tarefas do Windows | textos de follow-up e preparação para entrevista |

Correção de português: **LanguageTool rodando no próprio computador** (decidido e instalado em 2026-12-15: Java Temurin 21 + pacote Python `language_tool_python`, idioma `pt-BR`). Faz parte do `jf.py conferir`, sem IA. O serviço online do LanguageTool não deve ser usado, porque mandaria o currículo para fora.

## 4. Perguntas do setup (formulário fixo, uma rodada só)

1. Cargos que quer e cargos que descarta.
2. Tipos de contrato aceitos (CLT, PJ, estágio, temporário, jovem aprendiz, autônomo).
3. Modalidade (remoto, híbrido, presencial) e, se não for só remoto, as cidades aceitas.
4. Nível da vaga (primeiro emprego, estágio, júnior, pleno, sênior).
5. Cidade, fuso, horários e escalas aceitos.
6. Salário mínimo aceito e benefícios essenciais.
7. Escolaridade (com curso e previsão de término, se estiver estudando) e idiomas com o nível.
8. Experiências, cursos, ferramentas e certificados que não estão no currículo.
9. Computador e internet próprios (só se aceitar remoto).
10. Palavras que devem eliminar a vaga (ex.: "comissão", "meta agressiva").
11. Link do LinkedIn, se tiver.

As perguntas 1 a 7, 9, 10 e 11 têm resposta curta ou de escolha, então viram um **formulário fixo** gerado e lido por script (`jf.py formulario` e `jf.py preferencias`), sem IA. As opções vêm com explicação simples (ex.: "PJ (você emite nota fiscal como empresa)").

**Formato (pronto desde 2026-12-15):** um arquivo Markdown que a pessoa preenche em qualquer editor de texto: marca opções com X (`- [X] CLT (carteira assinada)`) e escreve respostas curtas depois dos dois-pontos (`Cidade onde você mora (*): Recife`). As perguntas ficam definidas no código (`src/jobfinder/dominio/formulario.py`), que gera e lê o arquivo. O script aceita variações comuns ("[x]", "R$ 1.800,00", "Inglês básico", nome do estado por extenso), mostra todos os problemas de uma vez e não grava nada se houver erro. O que o currículo e o perfil anterior já dizem vem preenchido, para a pessoa conferir. Se a pessoa preferir, o agente faz as perguntas no chat e copia as respostas para o arquivo com as palavras dela.

A IA entra só na pergunta 8 e nas lacunas do currículo: o perfilador lê o currículo e grava em `entrada/analise.md` as dúvidas específicas daquela pessoa (ex.: "o currículo diz 'atendimento' em 2021, mas não diz a empresa"). Se o currículo já responde uma pergunta, ela vira confirmação.

Regra: a IA só usa o que estiver no currículo ou nas respostas. Se faltar informação, pergunta de novo.

## 5. Estrutura do projeto

```
JobFinder/
├── CLAUDE.md                  # regras fixas e padrões de código
├── README.md                  # apresentação no GitHub
├── .gitignore  .gitattributes # pessoas/, .env e .venv ficam fora do git
├── pyproject.toml  uv.lock    # projeto, dependências fixadas (uv) e config de ruff/mypy/pytest/bandit
├── .pre-commit-config.yaml    # checagens automáticas antes de cada commit
├── jf.py                      # atalho: python jf.py <comando> (chama src/jobfinder/cli.py)
├── src/jobfinder/
│   ├── dominio/               # regras puras: perfil, pessoa, vaga, lista de vagas, controle, erros
│   ├── servicos/              # casos de uso: pessoas, setup, busca, filtro (filtrar, nota), candidatura
│   ├── infra/                 # arquivos, CSV, HTTP (navegador educado), DOCX, LanguageTool local
│   │   └── fontes/            # um robô por plataforma (gupy.py, n99jobs.py) e a página de uma vaga (pagina_vaga.py)
│   ├── contratos.py           # Protocols entre as camadas
│   └── cli.py                 # linha de comando (logging, nunca print)
├── tests/unit/  tests/integracao/   # pytest, sem internet
├── .pessoa-ativa              # id da pessoa ativa (gravado pelo jf.py)
├── modelos/
│   └── perfil-modelo.yml      # formato e valores aceitos do perfil.yml
│                              # (o visual do curriculo.docx fica em src/jobfinder/dominio/curriculo_md.py)
├── pessoas/
│   └── <id>/
│       ├── info.yml           # nome e data de cadastro
│       ├── entrada/           # currículo original, curriculo.txt, formulario.md, analise.md,
│       │                      # respostas.md, habilidades.yml
│       ├── perfil.yml         # gravado só pelo jf.py preferencias: formulário + habilidades.yml
│       ├── curriculo-base.md  # currículo mestre, fonte única de verdade
│       ├── vagas/
│       │   ├── bruto/<fonte>.json   # saída de cada fonte (script)
│       │   ├── candidatas.json      # vagas que passaram nos filtros objetivos (script)
│       │   ├── avaliacao/<vaga>.json # leitura da IA, uma por vaga
│       │   ├── vagas.csv            # lista de vagas com nota e status; abre no Excel (script)
│       │   ├── descartadas.csv      # com o motivo (script)
│       │   └── perguntas.md         # requisitos incertos agrupados (script)
│       ├── candidaturas/
│       │   └── AAAA-MM-DD-empresa-cargo/
│       │       ├── vaga.md  vaga.json  curriculo.md  curriculo.docx  mensagem.md
│       │       ├── conferencia.md   # resultado do jf.py conferir
│       │       └── revisao.md       # parecer do revisor (se usado)
│       └── acompanhamento.md
└── .claude/
    ├── commands/  pessoa.md  setup.md  triar.md  apply.md  interview.md  followup.md
    └── agents/    perfilador.md  leitor-vagas.md  redator.md  revisor.md
```

### 5.1 Várias pessoas sem confusão

- **Pessoa ativa.** O `jf.py` guarda em `.pessoa-ativa` com quem o sistema está trabalhando. `/pessoa` lista, cadastra (`/pessoa nova Nome`) e troca (`/pessoa <id>`).
- **Identificação sempre visível.** Todo comando começa com `python jf.py ativa`, e a resposta começa com "Pessoa: <nome>". Sem pessoa ativa, o sistema pergunta e não adivinha.
- **Isolamento.** Cada script e cada agente recebe a pasta da pessoa e só lê e grava dentro dela.
- **Nomes iguais.** Se já existe uma pessoa com o mesmo id, o script cria `nome-2` e avisa.
- **Privacidade.** Os dados pessoais ficam só em `pessoas/`, que está no `.gitignore`.
- Para acesso de cada pessoa só aos próprios dados, ver a seção 12 (login).

## 6. CLAUDE.md (regras fixas)

As regras ficam no próprio `CLAUDE.md`, para não haver duas versões. Resumo: uma pessoa por vez e com isolamento total; português do Brasil em linguagem simples; nunca inventar dados; nunca enviar nada; não contornar login nem captcha; registrar a fonte de cada vaga; vaga ambígua vai para "verificar"; requisito incerto vai para "perguntar" antes de julgar; **script primeiro, IA só onde for preciso**.

## 7. Scripts

### 7.1 Já existem (`jf.py`)

| Comando | O que faz |
|---|---|
| `novo`, `lista`, `usar`, `ativa` | cadastro e pessoa ativa |
| `curriculo` | encontra o currículo e converte DOCX e PDF para texto (pypdf); PDF escaneado vai direto para a IA |
| `formulario [--refazer]` | gera `entrada/formulario.md`, já preenchido com o perfil atual e o óbvio do currículo (cidade, UF, e-mail, telefone, LinkedIn) |
| `preferencias` | lê o formulário respondido e grava o `perfil.yml` (parte fixa do formulário + `entrada/habilidades.yml` do perfilador); a pergunta 8 vai para `respostas.md` |
| `validar` | confere campos e valores do `perfil.yml` |
| `resumo` | mostra o perfil em linguagem simples |
| `buscar [fonte]` | robôs da Gupy e da 99jobs (detalhes na seção 7.3), descrição das vagas da 99jobs e filtro |
| `filtrar` | deduplica e aplica os filtros objetivos (seção 9) → `candidatas.json`, `descartadas.csv` e `vagas.csv` |
| `link <endereço>` | lê a página de uma vaga achada pela pessoa (JSON-LD `JobPosting` ou o texto da página) e filtra |
| `triar` | prepara as vagas que o leitor-vagas ainda não leu (`vagas/avaliacao/entrada/`), em lotes de 10 |
| `nota` | junta a leitura da IA aos filtros, soma a nota (seção 10) e grava `vagas.csv` e `perguntas.md` |
| `responder "<requisito>" sim\|nao [detalhes]` | grava a resposta da pessoa em `entrada/respostas.md` e `entrada/requisitos.yml` |

### 7.2 Novos

| Comando | O que faz | Bibliotecas |
|---|---|---|
| `buscar`, `filtrar`, `link` | **prontos** (ver 7.1) | requests |
| `preparar <vaga>` | **pronto**: cria a pasta da candidatura, o `vaga.md` e o `vaga.json` | — |
| `conferir <vaga>` | **pronto**: checagens fixas do currículo e da mensagem (seção 8.2) → `conferencia.md` | language-tool-python |
| `confirmar "<dado>" sim\|nao` | **pronto**: grava em `respostas.md` a resposta sobre um dado sem origem | — |
| `docx <vaga>` | **pronto**: converte `curriculo.md` em `curriculo.docx` (leiaute em `dominio/curriculo_md.py`) | python-docx |
| `pendentes` | lista candidaturas sem resposta há mais de X dias | — |

### 7.3 Fontes de vagas

Verificação feita em 2026-12-15: nenhuma plataforma tem API pública de vagas para candidatos (as APIs da Gupy, Catho e Indeed são só para empresas clientes, com chave de acesso).

**Regra decidida pelo usuário em 2026-12-15:** usar robô (script de busca) em toda plataforma que **não proíbe robôs**, ou seja: os termos de uso não proíbem robôs, scraping ou acesso automatizado **e** o robots.txt não bloqueia a página de busca. O uso é pessoal e não comercial, e a saída é um arquivo CSV que abre no Excel (seção 7.4).

| Plataforma | Termos de uso | robots.txt | Robô? |
|---|---|---|---|
| **Gupy** | proíbem "agregar, copiar ou duplicar" (01/07/2026); não falam de robôs | libera tudo | **sim**, com os limites abaixo |
| **99jobs** | proíbem "copiar ou duplicar" e uso comercial sem autorização; não falam de robôs | sem regras | **sim**, com os limites abaixo |
| InfoJobs | **proíbem robôs e scripts de forma explícita** (23/04/2025) | libera a busca | não: só link colado |
| Indeed | **proíbem scraping, bots e atividades automatizadas** (01/04/2026; conferido no texto completo) | libera parte da busca | não: só link colado |
| Vagas.com | proíbem reproduzir conteúdo e usar programas que interfiram no site (01/07/2026) | **bloqueia a busca** | não: só link colado |
| Catho | não lidos (o site recusa acesso automático) | **bloqueia a busca** | não: só link colado |
| Portais das empresas-alvo | caso a caso | caso a caso | só depois de verificar termos e robots.txt |

Observação: Gupy e 99jobs proíbem "copiar ou duplicar" conteúdo, sem falar de robôs. O usuário decidiu que isso não impede o robô, porque o uso é pessoal, não comercial, e a lista não é publicada.

**Limites de todo robô** (valem para qualquer plataforma liberada):
- uma vez por dia, no máximo, por pessoa (**desligado temporariamente desde 2026-12-15** para os testes, por `[tool.jobfinder] limite_diario = false` no `pyproject.toml`; religar antes de usar com pessoas reais);
- uma busca por cargo desejado da pessoa, até 3 páginas de resultados por busca (`paginas_por_cargo`, máximo 5; decisão do usuário em 2026-12-15, antes era só a primeira página), parando antes se uma página vem vazia, menor que a primeira ou sem vaga nova; pausa de pelo menos 5 segundos entre as páginas;
- só páginas públicas: nunca login, nunca endereços internos (ex.: `private-api` da Gupy);
- guardar só o necessário para avaliar a vaga (nome, empresa, cidade, modalidade, contrato, datas, descrição, link, fonte, data da coleta);
- a lista de vagas é de uso pessoal: nunca publicar, vender nem compartilhar a lista fora do sistema;
- parar na hora e avisar se aparecer erro 403/429, captcha ou pedido de login; não tentar de novo no mesmo dia;
- antes de cada rodada, o script relê o robots.txt; se a busca passar a ser bloqueada, a fonte é desligada sozinha e o usuário é avisado;
- se os termos de uma plataforma mudarem e passarem a proibir robôs, a fonte é desligada.

**Detalhe da Gupy:** a página `portal.gupy.io/job-search/term=<termo>` já traz as vagas em formato de dados (`__NEXT_DATA__` → `initialJobList`), 12 por página, com descrição, contrato, modalidade, datas e link.

**Detalhe da 99jobs:** a página `www.99jobs.com/opportunities/filtered_search?search[term]=<termo>` traz cartões (`<a class="opportunity-card">`, cerca de 20 a 25 por página) com título, nível, modalidade, cidade/UF e empresa. **Não traz descrição, contrato nem data de publicação.** Quando o título vem cortado, o robô usa o título do endereço (sem acentos). A descrição é lida na página da vaga (dados `JobPosting`), só para as vagas que passam nos filtros, até 20 por rodada (decisão de 2026-12-15; ver seção 0).

**Implementado em 2026-12-15** (`src/jobfinder/infra/navegador.py`, `infra/fontes/gupy.py`, `infra/fontes/n99jobs.py`, `servicos/busca.py`, `infra/armazem_vagas.py`). Teste com "auxiliar administrativo": 12 vagas da Gupy e 20 da 99jobs. Travas testadas com respostas simuladas: robots.txt proibindo, erro 429, captcha e pedido de login. Com a pessoa fictícia (3 cargos): 36 vagas da Gupy e 41 da 99jobs.

**Link colado (`jf.py link <endereço>`, pronto):** em qualquer plataforma, inclusive nas que proíbem robô (InfoJobs, Indeed), a pessoa pode colar o link de uma vaga que achou navegando; o script lê só aquela página, uma vez, **desde que o robots.txt do site deixe** (decisão do usuário em 2026-12-15). Recusa endereço IP, `localhost` e nomes de rede interna; para em login, captcha ou bloqueio. Guardado em `bruto/link.json`.

Nunca contornar login, captcha ou bloqueio. Uma plataforma nova só recebe robô depois de verificar os termos e o robots.txt e registrar nesta tabela.

### 7.4 Saída: arquivos CSV (abrem no Excel)

**Decisão de 2026-12-15: CSV no lugar da planilha `.xlsx`.** Motivos: é texto simples, então a IA e os scripts leem direto, sem conversão (o `.xlsx` é um arquivo compactado que a IA não lê sem ferramenta); não precisa da biblioteca `openpyxl`; arquivo menor; abre no Excel com dois cliques. Perdas: o link não fica clicável no Excel (é preciso copiar), não há abas nem formatação, e o Excel mostra um apóstrofo antes de textos que começam com `=`, `+`, `-` ou `@` (proteção contra fórmulas vindas dos sites).

Formato: separador `;` e UTF-8 com BOM, para o Excel em português abrir com as colunas e os acentos certos. Arquivos, gravados só por script (`jf.py buscar`, `jf.py filtrar` e `jf.py nota`):
- **`vagas.csv`:** as vagas que passaram no filtro: nota, status (novo, verificar, perguntar, candidatado...), alertas (por que conferir), cargo, empresa, cidade, UF, modalidade, contrato, datas, fonte, link, termo buscado, vista pela 1ª vez, última coleta, observações. Vaga com requisito incerto fica com status "perguntar".
- **`descartadas.csv`:** vaga, empresa, motivo, fonte, link e data.
- **`perguntas.md`:** requisitos incertos agrupados, para o agente principal fazer as perguntas.

O arquivo é reescrito a cada rodada; as colunas Nota, Status e Observações, preenchidas à mão, são preservadas pelo link da vaga. Os status "novo" e "verificar" são do script; qualquer outro foi escrito pela pessoa e nunca é trocado, e essa linha fica na lista mesmo que a vaga seja descartada depois (o motivo aparece em Alertas). As vagas ficam guardadas por 60 dias desde a última coleta (`bruto/<fonte>.json`). Se o arquivo estiver aberto no Excel, o script avisa e não grava.

## 8. Agentes de IA (arquivos em .claude/agents/)

| Agente | Função | Ferramentas | Modelo sugerido |
|---|---|---|---|
| perfilador | Lê o currículo, o perfil (formulário) e as respostas, aponta lacunas e contradições, grava `curriculo-base.md` e `entrada/habilidades.yml` (palavras-chave, requisitos que não tem, pendências). Nunca grava o `perfil.yml`: quem junta tudo é o `jf.py preferencias` | Read, Write, Glob | o mais capaz |
| leitor-vagas | **Pronto.** Lê só as vagas que passaram nos filtros objetivos. Para cada uma, grava `avaliacao/<vaga>.json` com: requisitos (tem / não tem / incerto, nome padronizado, obrigatório ou desejável), compatibilidade do cargo (0 a 30), clareza (0 a 10), empresa identificada (sim/não), exigências escritas no texto (escolaridade, idiomas, nível, contrato, modalidade) e sinais de golpe sutis | Read, Write | Sonnet (decisão de 2026-12-15) |
| redator | **Pronto.** Gera `curriculo.md` e `mensagem.md` para UMA vaga; na rodada 2 corrige o que o `conferencia.md` aponta | Read, Write | Opus |
| revisor (opcional) | **Pronto.** Só o que o script não pega: exagero de experiência, mudança de sentido, tom | Read | Sonnet |

Saíram: **buscador** (virou `jf.py buscar`) e **triador** (virou `jf.py filtrar` + leitor-vagas + `jf.py nota`).

Princípios:
- Todo agente recebe a pasta da pessoa (`pessoas/<id>/`) e trabalha só dentro dela.
- Cada agente tem uma função só e ferramentas mínimas. O revisor não tem Write: só aponta.
- Comunicação por arquivos. Cada agente grava em arquivo próprio (`avaliacao/<vaga>.json`, pasta da vaga); arquivos compartilhados (`vagas.csv`, `acompanhamento.md`) só são escritos por script ou pelo agente principal.

### 8.1 Paralelismo e custo
- Sem buscadores de IA, a busca não gasta tokens.
- leitor-vagas: em lotes (ex.: 10 vagas por chamada), só com as candidatas. Uma vaga já avaliada não é avaliada de novo (o script pula se `avaliacao/<vaga>.json` existe).
- `/apply`: até 5 redatores ao mesmo tempo, um por vaga.

### 8.2 Conferência do currículo gerado

**Trava contra invenção (por script).** Toda data, empresa, cargo, curso, ferramenta ou certificado do texto gerado precisa ter uma origem. São aceitas, em pé de igualdade:
- o `curriculo-base.md`;
- **qualquer resposta dada pela própria pessoa**, em qualquer rodada de perguntas: no setup ou nas perguntas sobre as vagas (seção 10.1). A pessoa pode ter esquecido de colocar algo no currículo, e o que ela informar depois vale tanto quanto o currículo.

Para isso funcionar:
- toda resposta da pessoa é gravada em `entrada/respostas.md` assim que é dada, com a data e a rodada (ex.: "2026-12-20, perguntas das vagas: sabe Excel avançado, usou na empresa X em 2023");
- o `jf.py conferir` consulta o currículo base **e** o `respostas.md`. A mesma checagem vale para o próprio `curriculo-base.md` gerado pelo perfilador, contra o currículo original e as respostas (no teste de 2026-12-15 o perfilador acrescentou uma palavra sem origem). Não depende de o perfilador já ter levado a resposta para o currículo base;
- se o perfilador ainda não atualizou o currículo base, o script só avisa ("informação vinda das respostas de 2026-12-20, ainda fora do currículo base"), sem reprovar.

Se uma informação não estiver em nenhum dos dois, ela **não é descartada nem dada como mentira**: o script marca como "confirmar" e o agente principal pergunta à pessoa ("o currículo para a vaga X diz que você usou SAP; isso está certo? onde e quando?"). Se a pessoa confirmar, a resposta vai para `respostas.md` e o item é aceito. Se não confirmar, o item sai do texto.

**Outras checagens do script (`jf.py conferir`)**, que reprovam o texto:
- a mensagem não cita a empresa e o cargo;
- falta a palavra-chave principal da vaga que a pessoa tem;
- erro de português encontrado pelo LanguageTool local.

Pelo revisor de IA (opcional), reprova se: exagera a experiência ou muda o sentido de algo do currículo base ou das respostas.

Máximo de 2 rodadas de correção; depois disso, entrega com o parecer anotado.

## 9. Filtros eliminatórios

Os filtros dependem do perfil de cada pessoa. Coluna "quem" diz quem aplica.

| Descartar se a vaga... | Quem |
|---|---|
| estiver encerrada ou com mais de 30 dias | script |
| tiver alguma palavra de `palavras_eliminatorias` ou um cargo de `cargos_descartados` | script |
| tiver salário informado (número) abaixo de `salario_minimo` | script |
| tiver contrato ou modalidade fora do aceito, quando a fonte informa em campo próprio | script |
| for híbrida/presencial fora de `cidades_aceitas`, quando a cidade vem em campo próprio; a cidade é comparada junto com a UF (sem sigla, vale o estado onde a pessoa mora; outro estado: "Juazeiro-BA") | script |
| cobrar taxa, curso pago ou investimento; prometer "ganhos fáceis" (lista de palavras) | script |
| pedir dado bancário, só WhatsApp, comprar kit, PcD, banco de talentos, trainee, sem cidade ou sem descrição | script **não descarta**: status "verificar" com o motivo em Alertas |
| empresa confidencial ou sigilosa, ou "confidencial" no título da vaga | script **descarta** (decisão do usuário em 2026-12-15) |
| empresa não informada ou "não divulgada" | script **não descarta**: "verificar" (conferir quem contrata antes de mandar dados) |
| sem cidade no campo, mas com um município no título ("- Marabá", "filial presidente prude", "\| Campos do Jordão - SP"), conferido na lista de municípios do IBGE (`src/jobfinder/dados/municipios.csv`) | script: a cidade do título vale como a do campo (descarta se estiver fora das aceitas). Bairro ("Vila Leopoldina", "filial jardim florestal") ou nome que existe em vários estados sem UF não decide: "verificar", com o local do título no aviso |
| modalidade do campo diferente da escrita no título ou na descrição ("modelo de trabalho: híbrido", "100% remoto"); cidade do campo diferente da escrita como "Cidade/UF" (ou "\| Cidade - UF" no título), quando uma é aceita e a outra não; cidade só no texto e fora das aceitas | script **não descarta**: "verificar". Se a vaga pode ser remota e a pessoa aceita remoto, a cidade não descarta |
| tiver contrato, modalidade, nível, escolaridade ou idioma acima do perfil, quando isso só aparece no texto livre | IA (leitor-vagas), e o script aplica a regra |
| tiver sinais de golpe sutis (empresa sem identificação, texto incoerente) | IA marca, script descarta ou manda para "verificar" |

A ordem da escolaridade segue `modelos/perfil-modelo.yml` (vaga que aceita "cursando" serve para `superior_cursando`). Vaga só comissionada ou "cooperada" conta como autônomo.

Os filtros de golpe, taxa e data valem para todas as pessoas. Os filtros só valem quando a informação é certa. Se não se sabe se a pessoa cumpre um requisito, a vaga não é descartada: vai para "perguntar" (seção 10.1).

## 10. Nota de aderência (A a D)

Calculada pelo **script** (`jf.py nota`), a partir das avaliações da IA:

| Item | Pontos | Quem dá o valor |
|---|---|---|
| Cargo compatível | 30 | IA (0 a 30) |
| Requisitos que a pessoa cumpre | 30 | script: proporção de requisitos "tem" × 30, com obrigatório valendo o dobro do desejável; sem requisitos = 30 |
| Salário e benefícios | 15 | script, quando informado; sem informação = 7 |
| Empresa identificada | 15 | script, a partir do campo da IA e da fonte |
| Clareza da vaga | 10 | IA (0 a 10) |

A = 80+, B = 65–79, C = 50–64, D = abaixo de 50. Só A e B seguem para a candidatura. Vaga com "verificar" nunca recebe A (a nota fica limitada a B). Empresa com alerta de "não identificada" vale 0 no item empresa. Requisito obrigatório que a pessoa disse não ter só baixa a nota e vira alerta (decisão de 2026-12-15).

### 10.1 Requisitos incertos

1. O leitor-vagas classifica cada requisito: **tem** (está no currículo base ou nas respostas), **não tem** (está em `requisitos_que_nao_tem`) ou **incerto** (não aparece em lugar nenhum). Usa nomes padronizados (ex.: "Excel avançado"), para o script conseguir agrupar.
2. Se houver algum requisito incerto (obrigatório ou desejável, decisão de 2026-12-15), o script dá o status "perguntar", não dá nota e grava em `vagas/perguntas.md` o requisito com as vagas que pedem ele.
3. O agente principal faz uma única pergunta por requisito. Exemplo: "3 vagas pedem Excel avançado (tabela dinâmica, PROCV). Você sabe usar? Onde aprendeu ou usou, e quando?"
4. As respostas vão na hora (`jf.py responder`) para `entrada/respostas.md`, com a data e a rodada, e o sim/não para `entrada/requisitos.yml`. A partir desse momento já valem como origem para o currículo (seção 8.2). O perfilador atualiza depois: o que a pessoa tem entra no currículo base; o que não tem entra em `requisitos_que_nao_tem`.
5. O script reavalia só as vagas com status "perguntar" (sem chamar a IA de novo, porque os requisitos já foram extraídos).

## 11. Viabilidade

**Viável, e mais barato que a v3.**

- **Custo.** A IA só roda em três pontos: perfilador (uma vez por pessoa, mais as atualizações), leitor-vagas (só candidatas, uma vez por vaga) e redator (só vagas escolhidas). Busca, filtros, nota, DOCX e lembretes não gastam tokens.
- **Rotina.** A busca diária (`jf.py buscar` + `filtrar`) pode ser agendada no Windows sem IA. A leitura das vagas novas pela IA roda quando a pessoa pedir, ou em lote uma vez por dia.
- **Qualidade da busca.** Depende do que cada fonte permite. Nas plataformas sem robô, só entram as vagas que a pessoa colar.
- **Alucinação no currículo.** A trava do script (seção 8.2) confere cada dado contra o currículo base e as respostas da pessoa; o que não tiver origem vira pergunta, não é aceito em silêncio. A pessoa revisa tudo antes de enviar.
- **Subagentes chamando subagentes.** Não é necessário: a orquestração fica nos comandos e scripts.

## 12. Login por pessoa (proposta, a decidir)

**Pergunta:** é possível cada pessoa entrar com um login simples e ver só as próprias informações?

**Sim, mas não dentro do Claude Code.** Hoje o sistema roda no Claude Code, numa pasta do computador. Quem abre o Claude Code ali vê todas as pastas em `pessoas/`, e "pessoa ativa" é só uma organização, não uma proteção. Para cada pessoa ver só o que é dela, é preciso uma **interface própria** (um pequeno site) entre a pessoa e os arquivos.

### Como ficaria

- Um site simples em Python (Flask ou FastAPI), usando os mesmos scripts da seção 7.
- Cada pessoa tem usuário e senha. A senha é guardada só como hash (embaralhada de forma que não dá para recuperar), nunca em texto.
- Depois do login, o site só abre a pasta `pessoas/<id>/` daquela pessoa. O id vem da sessão de login, nunca de algo que a pessoa digita no endereço.
- Telas: enviar currículo, responder o formulário, ver as vagas e as perguntas, baixar os currículos e mensagens prontos, marcar o status das candidaturas.
- Um usuário **administrador** (você) cadastra as pessoas e vê todas.

### Onde a IA entra nesse modelo

Duas opções:
1. **Administrador roda a IA no Claude Code** (mais simples e sem custo extra de API): a pessoa usa o site para enviar dados e ver resultados; você roda `/setup`, `/triar` e `/apply` quando houver pendências.
2. **O site chama a API do Claude** direto (automático): precisa de uma chave de API paga por uso, e os três agentes viram chamadas de API dentro dos scripts.

### Onde o site roda

| Opção | Vantagem | Cuidado |
|---|---|---|
| Só no seu computador / rede de casa | simples, dados não saem de casa | as pessoas precisam estar na mesma rede, ou no seu computador |
| Servidor na internet | cada pessoa acessa de onde estiver | exige HTTPS, cuidado com segurança e com a LGPD (lei de proteção de dados pessoais): avisar o que é guardado, permitir apagar os dados |

Importante: o login só protege quem entra **pelo site**. Se as pessoas também tiverem acesso à pasta no seu computador, conseguem abrir os arquivos dos outros. O isolamento real exige que só o site (e o administrador) acesse `pessoas/`.

### Sugestão

Terminar e testar o fluxo por scripts (fases 1 a 4) primeiro. O site com login entra como fase 6, reaproveitando os mesmos scripts, começando pela opção "administrador roda a IA" e na rede de casa.

## 13. Fases de implementação

1. **Base** (**concluída em 2026-12-15**; ver seção 0). Estrutura de pastas, `CLAUDE.md`, `jf.py`, `/pessoa`, perfilador e `/setup`. Novos: `curriculo` com PDF, `formulario`, `preferencias`. Teste: 2 pessoas com perfis bem diferentes (ex.: ensino médio procurando CLT remoto e universitário procurando estágio híbrido); cada `perfil.yml` passa no `jf.py validar` sem misturar dados.
2. **Busca por script.** `jf.py buscar` com a Gupy e a 99jobs pela página de busca (limites da seção 7.3), link colado e `jf.py filtrar` (**concluída em 2026-12-15**; ver seção 0). Conferência manual de 20 vagas feita pelo usuário; alertas por e-mail não serão feitos.
3. **Leitura e nota.** leitor-vagas + `jf.py nota`. Ajustar até que 80% das vagas A e B passem na conferência manual, sem nenhum golpe.
4. **Candidatura.** `preparar`, redator, `conferir`, `docx`, revisor opcional, para 2 vagas (**implementada em 2026-12-15**; falta o teste com o redator de verdade em 2 vagas A ou B; ver seção 0).
5. **Rotina.** Mais fontes, `pendentes`, `/interview`, `/followup`. Agendar a busca diária no Windows.
6. **Login (se aprovado).** Site com login por pessoa (seção 12).

## 14. Como saber se funciona

- Zero informação inventada nos currículos gerados (conferência manual dos 10 primeiros; a trava do script não pode deixar passar nenhuma sem origem no currículo base ou nas respostas da pessoa).
- Tempo do currículo ajustado até a mensagem pronta: menos de 10 minutos para 5 vagas.
- Custo por rodada medido: tokens só nos três pontos de IA.
- Resultado real: candidaturas enviadas por semana e respostas recebidas. Com menos de 1 resposta a cada 15 candidaturas, rever o currículo base e os cargos antes de aumentar o volume.

## 15. Riscos

- Bloqueio de sites ou mudança na página: cada fonte é um módulo separado, e o link colado continua funcionando quando um robô para.
- Gupy e 99jobs: os termos proíbem "copiar ou duplicar" conteúdo, sem falar de robôs. Risco aceito pelo usuário (uso pessoal, não comercial, lista não publicada), reduzido pelos limites da seção 7.3. A Gupy pode bloquear o acesso ou suspender a conta da pessoa, se ela usar conta; por isso o script nunca usa login.
- Vagas "remotas" que são híbridas: o script só confia no campo da fonte; no texto livre, a IA marca "verificar".
- Golpes de falsa vaga: lista de palavras no script + marcação da IA; conferir CNPJ e site oficial.
- Regras do script muito rígidas descartando vagas boas: `descartadas.csv` sempre guarda o motivo, para revisar.
- Login mal feito expor dados de outra pessoa: seguir a seção 12 (id só da sessão, senha com hash, pasta `pessoas/` sem acesso direto).
