# Plano: sistema de busca de emprego (scripts primeiro, IA só onde for preciso, várias pessoas)

Objetivo: cada pessoa envia o currículo e responde algumas perguntas. O sistema busca vagas e gera uma versão do currículo ajustada para cada vaga. O envio das candidaturas é sempre manual.

Nenhum filtro é fixo: tipo de contrato, modalidade, nível, idiomas e salário vêm do `perfil.yml` de cada pessoa. Regras de trabalho e padrões de código ficam no `CLAUDE.md`; este plano guarda o desenho do sistema e as regras de negócio.

## 0. Situação atual (2026-12-17)

| Fase | Situação | Falta |
|---|---|---|
| 1. Base | concluída em 2026-12-15: cadastro, currículo (DOCX, PDF, MD, TXT), formulário, preferências, `/setup` e perfilador | — |
| 2. Busca | concluída em 2026-12-15: `buscar` (Gupy e 99jobs), `filtrar`, `link`; conferência de 20 vagas feita pelo usuário. Melhorada em 2026-12-16: Gupy pelo endereço de dados (100 vagas por pedido) e por estado, com o nome real da empresa (sem "Oficial", "Carreiras"; nome completo do título quando houver); 99jobs com os filtros do site (estado, cidades, nível, PcD); salário por hora/dia/ano, confidencial pelo endereço, vaga republicada. Testada com duas pessoas fictícias em 2026-12-16 (só remoto). Em 2026-12-17: robôs do CIEE (estágio e aprendiz por cidade) e da Cia de Talentos (estágio e trainee), estágio só do nível que a pessoa cursa, limite diário removido; híbrido e presencial testados com pessoa real (Belém, Ananindeua e Marituba) | — |
| 3. Leitura e nota | implementada: leitor-vagas, `triar`, `nota` (0 a 100, boa = acima de 60, desde 2026-12-16), `responder`, `/triar`. Testada com duas pessoas fictícias em 2026-12-16 | conferência manual das vagas boas (meta: 80% certas, nenhum golpe) |
| 4. Candidatura | implementada: `preparar`, `conferir`, `confirmar`, `docx`, redator, revisor, `/apply`. Em 2026-12-16: partes fixas do currículo pelo script (redator escreve só `corpo.md`), contato obrigatório, nova ordem das seções, reprovação de cargo trocado, curso pedido pela vaga coberto pela Formação, no máximo 2 rodadas do redator (depois, a pessoa decide), conferência desatualizada se a vaga mudar. Testada com duas pessoas fictícias (6 candidaturas aprovadas, com DOCX) | conferência manual dos 10 primeiros currículos gerados |
| 5. Rotina | em andamento (2026-12-16): `guia` e `perguntas` (o script conduz o processo), `enviada`, `retorno`, `pendentes` (refaz `acompanhamento.md`) e `followup` (modelo fixo, sem IA) | `/interview`, busca diária agendada no Windows |
| 6. Login | — | a decidir (seção 11) |

**Pessoas:** duas pessoas fictícias de teste (`caio-ficticio-mendes` e `caio-ficticio-mendes-dois`), criadas em 2026-12-16; podem ser apagadas quando não forem mais úteis.

**Testes com pessoas fictícias (2026-12-16).** Engenheiro da Computação recém-formado, só remoto, CLT ou PJ, júnior, inglês intermediário; o segundo teste somou um curso de Gerenciamento de Projetos e cargos de projetos. Os dois foram do cadastro ao DOCX seguindo o `guia`, com as perguntas respondidas pelo `jf.py perguntas`.
- Primeiro teste: 37 vagas da Gupy, 14 passaram no filtro, 3 candidaturas; duas aprovadas na 2ª rodada do redator, uma presa por um defeito (palavra-chave de curso). Gerou as correções de 2026-12-16: curso pedido coberto pela Formação, escolaridade do perfil como origem ("formado", "graduação", "engenheiro"), rótulos e verbos comuns fora da trava contra invenção, `conferencia-base.md` fora da lista de currículos, limite de 2 rodadas do redator, trecho escrito pela própria pessoa não reprova no português, formulário pré-preenchido com escolaridade e idiomas, pendências do perfilador perguntadas pelo `perguntas`.
- Segundo teste: 26 vagas, 9 passaram, as 3 candidaturas aprovadas na 1ª rodada. Gerou: nome real da empresa na Gupy, conferência desatualizada quando a vaga muda, pergunta mostrando a linha do dado. Nenhuma vaga de projetos chegou à nota: as 4 remotas eram pleno ou sênior ou tinham mais de 30 dias.
- 99jobs: nenhuma vaga nos dois testes. Não é defeito: o site tem poucas vagas de TI (só 10 com "desenvolvedor" no título) e nenhuma remota; a busca procura a frase inteira no título.
- Java: instalado (Eclipse Temurin 21) e gravado em `JAVA_HOME` e no `Path` do usuário em 2026-12-16; terminais abertos antes disso não o acham.

**Teste com uma pessoa real (2026-12-15 e 16): considerado falha pelo usuário; encerrado em 2026-12-16 e a pasta enviada para a Lixeira do Windows.** Só remoto, CLT, júnior: de cerca de 145 vagas, 5 sobraram (1 B, 3 C e 1 D). O teste gerou as regras de 2026-12-16 das seções 9 e 10. **Diagnóstico (2026-12-16):**
- Gupy: as vagas presenciais vieram todas da primeira rodada, feita antes de a busca usar o filtro de modalidade do site, e continuavam no arquivo bruto (guardado por 60 dias); as rodadas com o filtro só trouxeram vagas remotas. Não é um defeito atual.
- 99jobs: as 30 vagas guardadas (25 presenciais) também eram da primeira rodada, sem o filtro no endereço. **Resolvido (2026-12-16):** os filtros do site (modalidade, estado, cidades, nível e PcD) foram testados direto na 99jobs e funcionam (seção 6).
- A Gupy já mostra as vagas mais novas primeiro, mas com o filtro "remoto" há poucas vagas por termo (ex.: 30 para "atendimento"); as páginas finais são de vagas antigas (40 de 61 remotas tinham mais de 30 dias). A página de busca não tem filtro de data. Mudança: a busca para de pedir páginas quando metade ou mais da página já tem mais de 30 dias.
- Conclusão: o problema principal é a oferta pequena de vagas 100% remotas nas duas fontes para esses cargos. Caminhos: mais fontes (fase 5) e conversar com a pessoa sobre aceitar híbrido na cidade dela.
- **Feito em 2026-12-16** depois do diagnóstico: a Gupy passou a ler 100 vagas por pedido (eram 12) e a buscar híbrido e presencial só nos estados das cidades aceitas, nas duas fontes (seção 6). Novas fontes verificadas: Glassdoor ficou "só link colado" (termos não lidos, busca bloqueia o robô).

**Teste com outra pessoa real (2026-12-17): retomado e encerrado no mesmo dia, dados guardados em `pessoas/`.** Estudante de Biblioteconomia, remoto ou presencial na região metropolitana de Belém; CLT, PJ, estágio e temporário. Gupy 65 vagas e 99jobs 4; 22 passaram no filtro; 19 lidas pelo leitor-vagas. Gerou: correções no formulário pré-preenchido (travessão, "Conclusão prevista", nível do idioma), preferências do formulário como origem na trava contra invenção, perguntas só quando podem mudar o resultado, curso obrigatório diferente = nota 0, áreas afins pela Cine Brasil do MEC, robôs do CIEE e da Cia de Talentos e a regra do nível do estágio. Parou com 9 vagas esperando 35 respostas dela (`jf.py perguntas`). **Retomada** com os robôs novos: CIEE 13 e Cia de Talentos 14 vagas a mais; as respostas foram dadas pelo chat, uma por vez, e as vagas que ela não quis viraram "descartada pela pessoa". Resultado: 9 vagas boas (acima de 60; antes, nenhuma), 9 candidaturas e um currículo geral aprovados na conferência, com DOCX. Gerou: página do programa da Cia de Talentos (e links encurtados), acentos de página sem charset, vaga descartada pela pessoa sem perguntas, PcD só para quem disse que é, semestre mínimo como observação, verificar com robô antes de perguntar, leitura da 99jobs com quebra de linha, nome da vaga como publicado na conferência e o currículo geral (`jf.py geral`).

**Limite diário removido (2026-12-17, decisão do usuário):** a regra de uma busca por dia (desligada desde 2026-12-15) saiu do código e da configuração. Continuam a pausa de 5 s, o robots.txt e as paradas por bloqueio.

**Pendências e decisões em aberto**
- Testar com uma pessoa real; os testes fictícios só usaram remoto (falta testar a busca por estado e cidade no híbrido e no presencial).
- Muitas perguntas de requisitos por vaga (41 para 5 vagas no primeiro teste): o usuário decidiu (2026-12-16) não limitar por enquanto.
- Custo da IA: com 100 vagas por pedido na Gupy, mais vagas chegam ao leitor-vagas. Se ficar caro, baixar `paginas_por_cargo`.
- Login por pessoa (seção 11).

## 1. Princípio: script primeiro, IA só onde for preciso

**Script** quando a tarefa segue uma regra que dá para escrever (filtro, conta, data, comparação), lê dados já organizados (formulário, YAML, CSV, JSON da página) ou organiza arquivos e formatos.

**IA** só para entender texto livre (currículo, descrição da vaga), escrever texto novo (currículo ajustado, mensagem, follow-up, entrevista) ou julgar o que não cabe em regra ("esse cargo combina com a experiência da pessoa?").

A IA devolve **dados simples** (sim/não, listas, classificações); o script faz as contas e grava os arquivos finais. A IA nunca decide a nota sozinha nem escreve em arquivos compartilhados.

## 2. Fluxo completo

Quem conduz é o script (2026-12-16): `jf.py guia` diz em que ponto a pessoa está e o próximo passo (sem gravar nada), e `jf.py perguntas` faz no terminal todas as perguntas pendentes: as do perfilador, os dados sem origem do currículo base e das candidaturas e os requisitos incertos. Os comandos de IA (`/setup`, `/triar`, `/apply`) só chamam os agentes quando o guia pede.

```
[0] jf.py novo "Nome"         (script) cria pessoas/<id>/ e deixa a pessoa ativa
[1] Pessoa coloca o currículo em pessoas/<id>/entrada/  (PDF, DOCX, MD ou TXT)
[2] jf.py curriculo           (script) converte PDF/DOCX em texto
    jf.py formulario          (script) gera o formulário; a pessoa responde
    jf.py preferencias        (script) grava o perfil.yml (pergunta 8 vai para respostas.md)
    /setup → perfilador       (IA) aponta lacunas; a pessoa responde; grava
                                   curriculo-base.md e entrada/habilidades.yml
    jf.py preferencias        (script) de novo: junta as habilidades ao perfil.yml
    jf.py validar             (script) confere o perfil.yml
[3] jf.py buscar              (script) robôs nas fontes que permitem → vagas/bruto/
    jf.py link <endereço>     (script) vaga achada pela pessoa em qualquer site
    jf.py filtrar             (script) deduplica e aplica os filtros objetivos
    /triar → leitor-vagas     (IA) só as candidatas: requisitos tem / não tem / incerto,
                                   cargo → vagas/avaliacao/<vaga>.json
    jf.py nota                (script) nota 0 a 100 → vagas.csv + perguntas.md
[3b] Requisitos incertos → jf.py perguntas (no terminal; ou responder pelo chat) → nota refeita
[4] Pessoa escolhe as vagas (ou "todas as boas", nota acima de 60)
[5] jf.py preparar <vaga>     (script) pasta da candidatura, vaga.md e vaga.json
    /apply → redator          (IA) corpo.md (só o que muda por vaga) e mensagem.md
    jf.py conferir <vaga>     (script) monta curriculo.md (partes fixas + corpo.md), trava contra invenção e checagens fixas
    jf.py confirmar           (script) resposta da pessoa sobre dado sem origem
    revisor                   (IA, opcional) só o que o script não pega
    jf.py docx <vaga>         (script) curriculo.docx
    jf.py conferir-base       (script) trava contra invenção no curriculo-base.md (depois do perfilador)
    jf.py geral               (script) currículo geral, sem vaga (2026-12-17): redator escreve com tudo o que a pessoa tem; conferir geral e docx geral, sem cobrar empresa e cargo; fora do acompanhamento
[6] Pessoa revisa e envia. jf.py enviada / retorno / pendentes / followup (script); /interview (IA)
```

## 3. Divisão entre script e IA

| Etapa | Script (sem IA) | IA |
|---|---|---|
| Pessoas e pastas | cadastrar, listar, trocar, mostrar a pessoa ativa | — |
| Setup | converter currículo; gerar e ler o formulário; gravar e validar o `perfil.yml`; conferir o `curriculo-base.md` (trava contra invenção) | lacunas do currículo, `curriculo-base.md`, listas de habilidades |
| Busca | robôs (Gupy e 99jobs), link colado, URL e data de coleta | — |
| Triagem | deduplicar; filtros objetivos (seção 9); nota (seção 10); perguntas agrupadas; CSVs; texto enxuto para a IA; clareza; empresa no campo do site | requisitos do texto livre; tem / não tem / incerto; cargo; empresa escondida no texto; golpe sutil |
| Candidatura | pasta e `vaga.md`; trava contra invenção; empresa, cargo e palavra-chave; português (LanguageTool local); DOCX | currículo e mensagem; revisão opcional de exagero |
| Acompanhamento | `acompanhamento.md`; envio e resposta; candidaturas sem resposta; follow-up por modelo; busca agendada | entrevista |

## 4. Perguntas do setup (formulário fixo)

1. Cargos que quer e cargos que descarta.
2. Tipos de contrato aceitos (CLT, PJ, estágio, temporário, jovem aprendiz, autônomo).
3. Modalidade (remoto, híbrido, presencial) e, se não for só remoto, as cidades aceitas.
4. Nível da vaga (primeiro emprego, estágio, júnior, pleno, sênior).
5. Cidade, fuso, horários e escalas aceitos.
6. Salário mínimo aceito e benefícios essenciais.
7. Escolaridade (curso e previsão de término, se estiver estudando) e idiomas com o nível.
8. Experiências, cursos, ferramentas e certificados que não estão no currículo (texto livre, vai para `respostas.md`).
9. Computador e internet próprios (só se aceitar remoto).
10. Palavras que eliminam a vaga (ex.: "comissão", "meta agressiva").
11. Link do LinkedIn, se tiver.
12. É pessoa com deficiência (PcD)? (campo `pcd`: sim, não ou sem resposta) Quer ver só vagas afirmativas, abertas a PcD? (campo `vagas_afirmativas`, desde 2026-12-16)

O formulário é um Markdown que a pessoa preenche em qualquer editor: marca opções com X (`- [X] CLT (carteira assinada)`) e escreve respostas curtas depois dos dois-pontos. As perguntas ficam em `src/jobfinder/dominio/formulario.py`. O script aceita variações comuns ("[x]", "R$ 1.800,00", estado por extenso), mostra todos os problemas de uma vez e não grava nada se houver erro. O que o currículo e o perfil anterior já dizem vem preenchido. Se a pessoa preferir, o agente pergunta no chat e copia as respostas com as palavras dela.

A IA entra só na pergunta 8 e nas lacunas do currículo: o perfilador grava em `entrada/analise.md` as dúvidas daquela pessoa.

## 5. Estrutura do projeto

```
JobFinder/
├── CLAUDE.md  README.md  PLANO-busca-emprego.md
├── pyproject.toml  uv.lock  .pre-commit-config.yaml
├── jf.py                      # atalho: python jf.py <comando>
├── src/jobfinder/
│   ├── dominio/               # regras puras
│   ├── servicos/              # casos de uso
│   ├── infra/                 # arquivos, CSV, HTTP, DOCX, LanguageTool
│   │   └── fontes/            # um robô por plataforma e a página de uma vaga
│   ├── dados/municipios.csv   # lista de municípios do IBGE
│   ├── contratos.py  cli.py
├── tests/unit/  tests/integracao/
├── modelos/perfil-modelo.yml  # formato e valores aceitos do perfil.yml
├── pessoas/<id>/              # dados de cada pessoa (fora do git; arquivos no CLAUDE.md)
└── .claude/commands/  .claude/agents/
```

**Várias pessoas sem confusão:** pessoa ativa em `.pessoa-ativa`; todo comando mostra "Pessoa: <nome>"; cada script e agente só lê e grava na pasta da pessoa; nome repetido vira `nome-2`; `pessoas/` nunca vai para o git. "Pessoa ativa" é organização, não proteção (ver seção 11).

## 6. Fontes de vagas

Nenhuma plataforma tem API pública de vagas para candidatos (verificado em 2026-12-15; as APIs da Gupy, Catho e Indeed são para empresas clientes). As buscas públicas da Gupy, do CIEE e da Cia de Talentos, porém, leem as vagas de endereços de dados sem login, usados pelos robôs desde 2026-12-16 e 2026-12-17 (abaixo).

**Regra do usuário (2026-12-15):** robô só onde os termos de uso não proíbem robôs, scraping ou acesso automatizado **e** o robots.txt não bloqueia a busca. Uso pessoal, não comercial; a lista nunca é publicada.

| Plataforma | Termos de uso | robots.txt | Robô? |
|---|---|---|---|
| **Gupy** | proíbem "agregar, copiar ou duplicar"; não falam de robôs | libera tudo | **sim** |
| **99jobs** | proíbem "copiar ou duplicar" e uso comercial; não falam de robôs | sem regras | **sim** |
| InfoJobs | **proíbem robôs e scripts** (23/04/2025) | libera a busca | não: só link colado |
| Indeed | **proíbem scraping e bots** (01/04/2026) | libera parte | não: só link colado |
| Vagas.com | proíbem reproduzir conteúdo (01/07/2026) | **bloqueia a busca** | não: só link colado |
| Catho | não lidos (recusa acesso automático) | **bloqueia a busca** | não: só link colado |
| Glassdoor | não lidos: a página dos termos recusa acesso automático (403, 2026-12-16) | libera só a 1ª página da busca (`/Vaga/`); bloqueia as páginas seguintes e o endereço de dados `/graph`, que o JobSpy usa | não: só link colado. A busca responde 403 (bloqueio) ao robô do JobFinder (teste de 2026-12-16, um pedido à 1ª página). Pedido do usuário em 2026-12-16; para rever, a pessoa lê os termos no navegador e cola as cláusulas sobre robôs |
| **CIEE** (estágio e aprendiz) | não há termos de uso: o link "Termos de uso" do rodapé abre a política de privacidade, que só trata de dados pessoais e não fala de robôs (lida em 2026-12-17) | `portal.ciee.org.br`: vazio (sem regras); `api.ciee.org.br`: não existe (404) | **sim** (2026-12-17, decisão do usuário: a mesma exceção da Gupy). Só a Vitrine de Vagas pública; a área logada (`web.ciee.org.br`) continua proibida |
| **Cia de Talentos** (estágio e trainee) | não há termos de uso no site; "Privacidade" leva a outro domínio (vencyone.cloud), não lido (2026-12-17) | `ciadetalentos.com.br`: libera tudo; `vagas.ciadetalentos.com.br`: não existe (404) | **sim** (2026-12-17, decisão do usuário: a mesma exceção da Gupy). Só o Painel de Vagas público; a lista da plataforma Globe (`rest/member/...`, pede login: 401) continua proibida |
| Portais de empresas | caso a caso | caso a caso | só depois de verificar e registrar aqui |

O "copiar ou duplicar" da Gupy e da 99jobs não impede o robô (decisão do usuário: uso pessoal, não comercial, lista não publicada).

**Limites de todo robô**
- Sem limite de rodadas por dia (removido em 2026-12-17, seção 0).
- Uma busca por cargo desejado (na Gupy, dividida por estado: abaixo), até `paginas_por_cargo` páginas por cargo (padrão 3, máximo 5; na Gupy divididas entre as buscas do cargo, pelo menos uma para cada), parando antes se a página vem vazia, menor que a primeira ou sem vaga nova; pausa de 5 s entre páginas.
- Se a pessoa não aceita todas as modalidades, usa o filtro do próprio site (Gupy: `workplaceTypes[]`; 99jobs: `search[acting_mode][]`). Juntar cargo e "home office" no termo foi testado e abandonado: a Gupy exige todas as palavras no título.
- **Gupy por estado** (2026-12-16, ideia do career-ops): a página pública de busca aceita `state=<estado por extenso>` (verificado com Pernambuco e São Paulo: só vêm vagas do estado). Quem aceita híbrido ou presencial e tem cidades aceitas com estado conhecido recebe, por termo, uma busca remota no Brasil todo e uma busca híbrida/presencial em cada estado das cidades aceitas. Isso corrige o problema do teste real (vagas presenciais de outros estados ocupando as páginas). As `paginas_por_cargo` páginas do cargo são divididas entre essas buscas (com 3 páginas e um estado: 2 da remota e 1 do estado), e cada busca lê pelo menos uma: só com mais estados do que páginas o total do cargo passa do limite (ex.: remota + 3 estados com 3 páginas = 4 páginas). A 99jobs faz o mesmo, e ainda filtra as cidades (abaixo). Sem cidades aceitas, ou com cidade sem estado, fica a busca de antes.
- Só páginas públicas: nunca login nem endereços internos (ex.: `private-api` da Gupy). Exceções (decisões do usuário): os endereços de dados que as buscas públicas usam, sem login e liberados pelo robots.txt: Gupy (2026-12-16), CIEE e Cia de Talentos (2026-12-17).
- Para na hora em 403/429, captcha ou pedido de login, sem tentar de novo no mesmo dia. Captcha só conta no texto visível (a 99jobs carrega o reCAPTCHA em toda página).
- Relê o robots.txt antes de cada rodada; se a busca for bloqueada, a fonte é desligada e o usuário avisado.
- Guarda só o necessário para avaliar a vaga, por 60 dias desde a última coleta.
- **Verificar com robô antes de perguntar** (decisão do usuário, 2026-12-17): o `triar` abre antes a página das vagas da 99jobs que vieram sem texto (a busca também abre; o `triar` tenta de novo as que falharam), e só então prepara a leitura da IA, que gera as perguntas. A página de cada vaga do CIEE pede login (`api.ciee.org.br/vagas/vitrine-vaga/<código>` responde 401): sem robô; a lista pública já traz tudo o que há. A Gupy já traz a descrição inteira na busca.
- O bloco de dados da página (JSON-LD) é lido mesmo com quebras de linha cruas dentro dos textos (a 99jobs publica assim; antes a página era dada como sem dados).
- Página sem charset no cabeçalho é lida como UTF-8 quando os bytes permitem (2026-12-17: as páginas da Cia de Talentos dizem UTF-8 só no HTML, e a biblioteca de rede supunha latin-1, quebrando os acentos).

**Gupy** (desde 2026-12-16, decisão do usuário; ideia do career-ops): `portal.gupy.io/api/job-search/jobs?jobName=<termo>&limit=100&offset=<início>`, o endereço de dados que a página de busca do portal usa. Traz 100 vagas por pedido (a página traz 12), com os mesmos campos (descrição, contrato, modalidade, datas, PcD), as mais novas primeiro. Filtros: `workplaceType` (modalidades separadas por vírgula) e `state` (estado por extenso). Teste real (2026-12-16, "assistente administrativo", sem filtro, 3 pedidos): 300 vagas, todas dos últimos 16 dias; pela página seriam 36. Mais vagas por cargo também quer dizer mais vagas para o leitor-vagas (IA) ler depois do filtro: se ficar caro, baixe `paginas_por_cargo`. Se o endereço mudar (o career-ops registra que um endereço anterior parou em outubro de 2026), a página `portal.gupy.io/job-search/term=<termo>` (`__NEXT_DATA__`, mesmos filtros como `workplaceTypes[]` e `state`) serve de volta.

**Projetos parecidos** (verificado em 2026-12-16): career-ops (MIT) e JobSpy (MIT) serviram de ideia, sem copiar código. Do JobSpy, os robôs do Indeed, LinkedIn e Glassdoor não foram usados: Indeed e Glassdoor são só link colado (tabela acima), e o robô do Glassdoor no JobSpy usa o `/graph`, bloqueado pelo robots.txt.

**99jobs:** `www.99jobs.com/opportunities/filtered_search?search[term]=<termo>` traz cartões sem descrição, contrato nem data. A descrição é lida na página da vaga (dados `JobPosting`) só para as vagas novas que passam nos filtros sem texto, até 20 por rodada. Vagas em subdomínios de empresas usam endereços internos: ficam como "verificar". **Filtros do site** (todos os do formulário verificados em 2026-12-16; não há endereço de dados: a busca em `.json` volta para a página inicial):
- `search[acting_mode][]` (modalidade) e `search[state]` (estado, pelo código do site: tabela fixa pelo nome, porque a lista mistura províncias argentinas com a mesma sigla) e `search[city][]` (nomes das cidades aceitas, sem diferença de acento; só junto com o estado). A busca híbrida/presencial de cada estado leva as cidades aceitas dele, como na Gupy (que filtra só o estado).
- `search[opportunity_level_ids][]` (nível): cada vaga tem um nível só, que mistura senioridade, contrato e tipo de cargo. A busca tira o que o perfil não aceita: senioridades fora de `niveis` (Júnior e Trainee para júnior ou primeiro emprego; Pleno; Especialista, Líder e Supervisor para pleno ou sênior; Sênior e gestão só para sênior), Estágio, Jovem Aprendiz, Freelancer e Autônomo fora dos contratos aceitos, e Voluntário sempre. Tipos de cargo (Assistente, Auxiliar, Atendente, Analista, Operador, Técnico, Tecnólogo, Consultor, "Todos os níveis") entram sempre. Perfil sem nível nem contrato: sem filtro de nível. Nível novo que o site criar fica de fora até entrar na tabela.
- `search[pcd]=true` (só vagas abertas a PcD): usado só quando a pessoa pede vagas afirmativas (`vagas_afirmativas: true`, decisão do usuário em 2026-12-16), porque PcD pode se candidatar a qualquer vaga. A Gupy não tem esse filtro na busca (testado: `disabilities=true` é ignorado), mas cada vaga diz se é aberta a PcD: o filtro do script descarta as que dizem que não.
- `search[category_ids][]` (área) não é usado: a área não existe no perfil (no teste, "RH e Administração" trouxe zero vagas para "assistente"). O filtro de empresa também não (não é preferência do perfil).

**CIEE** (desde 2026-12-17): a Vitrine de Vagas (`portal.ciee.org.br/quero-uma-vaga/`) lê `api.ciee.org.br/vagas/vitrine-vaga/publicadas?page=<n>&size=100&sort=codigoVaga,desc&codigoMunicipio=<código IBGE>&tipoVaga=<ESTAGIO|APRENDIZ>`; o código da cidade vem de `api.ciee.org.br/core/city/search?filter=<cidade>` (uma vez por cidade). A vitrine não busca por cargo nem informa a modalidade: o robô só roda nos recortes com cidades aceitas (híbrido ou presencial), traz as vagas de cada cidade uma vez por rodada (no primeiro termo) e só os tipos que a pessoa aceita (sem estágio nem aprendiz no perfil, não busca). A vaga não tem título: vira "Estágio - <área profissional>", e a descrição junta área, ramo da empresa, nível de ensino, semestre, bolsa, horário, benefícios e atividades. Teste real (2026-12-17, Belém, Ananindeua e Marituba, só estágio): 12 vagas. No modo `--teste` (sem perfil, sem cidades) não traz nada.

**Cia de Talentos** (desde 2026-12-17): o Painel de Vagas da página inicial faz POST em `vagas.ciadetalentos.com.br/applicant/rest/applicant/authentication/filter` com `{"locale": "pt"}` e recebe todos os processos de uma vez (35 em 2026-12-17). O robô lê a lista uma vez por rodada, sem filtro de cargo, e tira os processos com inscrições encerradas (`countFinishDays` negativo = encerrou há N dias; o positivo vira o prazo). Contrato: "Estágio Superior", "Estágio Técnico" e "Ensino Médio" = estágio; "Trainee" = trainee. A inscrição é feita pela pessoa na plataforma Globe (link da página do processo). Teste real (2026-12-17): 14 processos abertos, quase todos de empresas grandes e com local "Diversas". **Página do programa** (2026-12-17, depois do teste real): a lista traz só o tipo de contratação de muitos programas, e esses passavam de 60 só pela nota do cargo (Givaudan, Shell, Globo). Quando a descrição da lista tem menos de 600 caracteres, o robô abre a página do programa e junta até 15.000 caracteres do texto dela (com 8.000, os pré-requisitos da Boticário ficavam de fora), só se a página fica em `ciadetalentos.com.br` ou num subdomínio (robots.txt libera tudo). Páginas em sites de outras empresas (vale.com, hitachienergy.com...) não são abertas. **Bettha** (`vagas.bettha.com`, programa da Shell): robots.txt libera tudo, mas os termos de uso da plataforma (PDF "termos-bettha-v2.1", vigente desde 03/02/2025) proíbem "bots, crawlers, spiders ou ferramentas de automação": sem robô (verificado em 2026-12-17). Links encurtados (`marketing.ciadetalentos.com`, um Bitly com robots.txt que libera tudo) são seguidos só até ver o destino, sem abri-lo (`Navegador.destino`); se o destino fica no site da Cia de Talentos, a página é aberta (desde 2026-12-17). Até 20 páginas por rodada; bloqueio ou robots.txt param a abertura de páginas naquele endereço (cada programa tem o seu subdomínio; ex.: o da Samarco responde 403 ao robots.txt), mas a lista e os outros endereços seguem.

**Link colado (`jf.py link`):** em qualquer site cujo robots.txt deixe, inclusive InfoJobs e Indeed; uma página só, a pedido da pessoa. Recusa IP, `localhost` e rede interna. Sem dados organizados, guarda o texto da página e tira cargo e empresa do título. Alertas por e-mail não serão feitos.

## 7. Saída: arquivos CSV (abrem no Excel)

CSV no lugar de `.xlsx` (decisão de 2026-12-15): texto simples que a IA e os scripts leem direto. Separador `;`, UTF-8 com BOM. Texto que começa com `=`, `+`, `-` ou `@` recebe proteção contra fórmula.

- **`vagas.csv`:** vagas que passaram no filtro: nota, status (novo, verificar, perguntar ou o que a pessoa escrever), alertas, cargo, empresa, local, modalidade, contrato, datas, fonte, link, termo, observações.
- **`descartadas.csv`:** vaga, empresa, motivo, fonte, link e data.
- **`perguntas.md`:** requisitos incertos agrupados.

Reescrito a cada rodada. Nota, Status e Observações escritos à mão são preservados pelo link; status escrito pela pessoa nunca é trocado, e a linha fica mesmo se a vaga for descartada depois. Com o arquivo aberto no Excel, o script avisa e não grava.

## 8. Agentes de IA (`.claude/agents/`)

| Agente | Função | Ferramentas | Modelo |
|---|---|---|---|
| perfilador | lê currículo, perfil e respostas; aponta lacunas; grava `curriculo-base.md` e `entrada/habilidades.yml`; nunca o `perfil.yml` | Read, Write, Glob | o mais capaz |
| leitor-vagas | só candidatas: requisitos (tem / não tem / incerto, nome padronizado, obrigatório ou desejável, `comportamento` para soft skill), cargo (0 a 30), empresa identificada, exigências do texto, golpe sutil | Read, Write | Sonnet |
| redator | `corpo.md` (Objetivo, Resumo, Experiência, Cursos, Ferramentas) e `mensagem.md` de UMA vaga; rodada 2 corrige o que `conferencia.md` e `revisao.md` apontam | Read, Write | Opus |
| revisor (opcional, só se a pessoa pedir) | exagero, mudança de sentido, tom | Read | Sonnet |

Cada agente recebe a pasta da pessoa, tem uma função só e grava em arquivo próprio. Arquivos compartilhados (`vagas.csv`, `acompanhamento.md`) só são escritos por script ou pelo agente principal.

### 8.1 Paralelismo e custo
- A busca não gasta tokens.
- leitor-vagas em lotes de 20, só candidatas, com o texto enxuto pelo script (sem emojis e sem frases só sobre benefícios ou cultura da empresa); vaga já avaliada não é lida de novo.
- A busca para de pedir páginas de um termo quando metade ou mais da página já tem mais de 30 dias (a Gupy mostra as mais novas primeiro).
- `/apply`: até 5 redatores ao mesmo tempo, um por vaga; no máximo 2 rodadas de correção.

### 8.2 Conferência do currículo gerado (`jf.py conferir`)

**Trava contra invenção.** Todo número, data, e-mail, site e palavra com cara de nome (maiúscula ou sigla) precisa ter origem em uma de três fontes, que valem igual: `curriculo-base.md`, `entrada/respostas.md` (qualquer rodada, gravada na hora com data e rodada) ou o formulário (contato, escolaridade, idiomas).
- Aceita variações da mesma palavra ("organizei" e "organização"); palavras vizinhas sem origem viram um dado só ("Power BI").
- Dado só nas respostas passa com aviso (ainda fora do currículo base).
- Dado sem origem vira **confirmar**: o agente principal pergunta, `jf.py confirmar` grava; sim fica, não sai do texto.
- Respostas "não" e `requisitos_que_nao_tem` não valem como origem: reprovam. Um "sim" mais novo desfaz um "não" antigo.
- Requisito incerto da vaga no texto vira pergunta. Empresa e cargo da vaga só valem na seção "Objetivo" e na mensagem.
- Soft skill pedida pela vaga vale como origem, sem exemplo inventado.
- **Limites conhecidos:** a trava confere se o dado existe nas origens, não o contexto (um ano certo no lugar errado passa); palavras comuns em minúsculas também passam. Isso fica para o revisor e a conferência manual.

**Reprovam o texto:** algo que a pessoa disse não ter; mensagem sem a empresa ou sem o cargo; falta da palavra-chave principal; erro de ortografia, gramática ou pontuação do LanguageTool; título de experiência com cargo ou empresa diferente do currículo base. Sugestão de estilo só avisa.

**Cargo trocado** (2026-12-16, ideia do `cv-title-check` do career-ops): cada título `### Cargo - Empresa - período` da Experiência é comparado com o título do currículo base que tem o mesmo ano (o de mais palavras iguais). Palavra nova no cargo ou na empresa reprova ("Auxiliar" virou "Analista"); mudar o período, os meses ou a ordem não reprova. Pega o que a trava contra invenção deixa passar quando a palavra existe em outro ponto do currículo base. Sem ano no título, não compara.

**Palavra-chave principal:** o primeiro requisito obrigatório que a pessoa tem (ou o primeiro desejável), citado com o nível real da pessoa.

**Partes fixas pelo script** (2026-12-16): o redator escreve só o `corpo.md`. O `conferir` e o `docx` montam o `curriculo.md` com nome e contato do `perfil.yml` (e-mail e telefone obrigatórios: sem eles o currículo não é montado e o `validar` avisa), Formação e Idiomas copiadas do `curriculo-base.md` (ou, se faltarem lá, do `perfil.yml`) e o aviso de pessoa fictícia; o que o redator puser nessas partes é descartado. Ordem fixa (decisão do usuário, 2026-12-16): Objetivo, Resumo, Experiência, Formação, Cursos, Idiomas, Informações adicionais, outras e, por último, Ferramentas e habilidades (soft skills e o que a pessoa afirma saber fazer, sem precisar de comprovação). Candidaturas antigas, sem `corpo.md`, usam o `curriculo.md` inteiro.

**Correções sem IA** (2026-12-16, para evitar a rodada 2 do redator): o `conferir` corrige sozinho erro de ortografia de uma palavra com uma só sugestão que muda apenas acento ou maiúscula ("experiencia" → "experiência") e avisa no `conferencia.md`; o `confirmar ... nao --vaga` tira o dado dos itens curtos de lista do currículo ("- SAP", "- Excel, Word, SAP"; com nível, só o nível negado e os acima). Frases e a mensagem ficam para o redator.

**Situações:** aprovado, confirmar, reprovado ou incompleto (o corretor não rodou). O `docx` avisa, sem impedir, se o texto não foi aprovado ou mudou depois da conferência.

**LanguageTool:** só local (`pt-BR`, Java via PATH ou `JAVA_HOME`), nunca o serviço online. Palavras que existem nas origens (ex.: PROCV, nomes de empresas) não contam como erro de ortografia.

**DOCX:** A4, Times New Roman (corpo 11, títulos 13, nome 16), margens de 1,5 cm, **sem limite de páginas**.

## 9. Filtros eliminatórios

Valem só quando a informação é certa; requisito que não se sabe se a pessoa cumpre vai para "perguntar" (seção 10.1).

| Descartar se a vaga... | Quem |
|---|---|
| estiver encerrada ou com mais de 30 dias | script |
| tiver palavra de `palavras_eliminatorias` ou cargo de `cargos_descartados` | script |
| tiver salário informado abaixo de `salario_minimo` (bolsa-auxílio conta como salário; valor por hora, dia, semana ou ano vira valor por mês: 220 horas, 22 dias, 4,3 semanas, ano ÷ 12; ideia do JobSpy, 2026-12-16) | script |
| tiver contrato ou modalidade fora do aceito, em campo próprio | script |
| for híbrida/presencial fora de `cidades_aceitas`; cidade comparada com a UF (sem sigla, vale o estado da pessoa) | script |
| tiver só o município no título ("- Marabá", "\| Campos do Jordão - SP"), conferido na lista do IBGE | script: vale como a cidade do campo. Bairro ou nome em vários estados sem UF: "verificar" |
| for "remota" mas pedir presença (ida ou suporte presencial, carro próprio, técnico de campo, visitas, viagens) | script: conta como híbrida; sai para quem só aceita remoto, alerta para quem aceita híbrido (2026-12-16) |
| for exclusiva para PcD | script: descarta para quem não disse que é PcD (sem resposta também sai, decisão de 2026-12-17). Vaga afirmativa (aceita PcD) só alerta (2026-12-16) |
| não for aberta a PcD, e a pessoa pediu só vagas afirmativas (`vagas_afirmativas`) | script, pelo campo da fonte (Gupy); na 99jobs, a própria busca já filtra. Sem a informação, a vaga fica (2026-12-16) |
| for de empresa confidencial ou sigilosa, ou com "confidencial" no título ou no endereço da vaga (ex.: `vagasconfidenciais.gupy.io`) | script (2026-12-15; endereço desde 2026-12-16, ideia do career-ops) |
| for republicada: a mesma vaga (cargo, empresa e cidade) com outro código na mesma fonte, 14 dias ou mais depois da primeira | script **não descarta**: "verificar" (pode ser vaga que nunca fecha; ideia do career-ops, 2026-12-16) |
| cobrar taxa, curso pago ou investimento; prometer ganhos fáceis | script |
| pedir dado bancário, só WhatsApp, kit, banco de talentos, trainee; sem cidade, sem descrição ou sem empresa | script **não descarta**: "verificar" com o motivo em Alertas |
| tiver modalidade ou cidade do campo diferente da escrita no texto | script **não descarta**: "verificar"; se a vaga pode ser remota e a pessoa aceita remoto, a cidade não descarta |
| pedir contrato, modalidade, nível, escolaridade ou idioma acima do perfil só no texto livre | IA lê, script aplica |
| tiver sinais de golpe sutis | IA marca, script manda para "verificar" |

A ordem da escolaridade segue `modelos/perfil-modelo.yml`. Vaga só comissionada ou "cooperada" conta como autônomo. "Forma remota" de uma tarefa não é modalidade; só "forma de trabalho" é.

## 10. Nota de aderência (0 a 100)

Calculada pelo script (`jf.py nota`):

| Item | Pontos | Quem dá o valor |
|---|---|---|
| Cargo compatível | 30 | IA (0 a 30) |
| Requisitos que a pessoa cumpre | 30 | script: proporção "tem" × 30, obrigatório vale o dobro; sem requisitos = 30 |
| Salário e benefícios | 15 | script; sem informação = 7 |
| Empresa identificada | 15 | script (nome no campo do site, sem "não divulgada") e IA (o texto não esconde quem contrata); se um dos dois disser que não, 0 |
| Clareza da vaga | 10 | script (2026-12-16): 10 × itens explicados ÷ 7 (tarefas, requisitos, horário, benefícios, salário, local, contrato), pelos campos do site ou pelo texto |

A nota é a soma, de 0 a 100. **Boa = acima de 60**: só as vagas boas seguem para a candidatura (decisão do usuário, 2026-12-16; antes eram letras A a D, e só A e B seguiam).
- Vaga "verificar" mantém a nota, com o motivo em Alertas para a pessoa conferir.
- Requisito obrigatório que a pessoa não tem só baixa a nota e vira alerta.
- Sem metade ou mais dos requisitos obrigatórios: nota limitada a 60 (não conta como boa), com o alerta "não tem X de Y requisitos obrigatórios" (2026-12-16).
- A nota descarta a vaga quando a leitura da IA mostra modalidade não aceita (ex.: site diz remoto, texto mostra híbrido).

### 10.1 Requisitos incertos
1. O leitor-vagas classifica cada requisito: **tem** (currículo base ou respostas), **não tem** (`requisitos_que_nao_tem`) ou **incerto**, com nomes padronizados ("Excel avançado").
2. Qualquer requisito incerto (obrigatório ou desejável) deixa a vaga em "perguntar", sem nota, e vai para `perguntas.md`. Exceção (2026-12-17, decisão do usuário): o script calcula a melhor nota possível (todos os incertos como "tem"); se nem assim passa de 60, a vaga recebe essa nota na hora, com o motivo em Alertas, e os incertos dela não viram pergunta.
3. `jf.py perguntas` faz no terminal uma pergunta por requisito, agrupando as vagas (pelo chat, o agente principal faz o mesmo e grava com `responder`).
4. `jf.py responder` grava na hora em `respostas.md` (já vale como origem) e o sim/não em `requisitos.yml`; a nota é refeita sem IA.

**Estágio é do nível que a pessoa cursa** (2026-12-17, decisão do usuário; script, no filtro, `dominio/estagio.py`): estágio de nível médio é para quem cursa o ensino médio, de nível técnico para quem cursa um curso técnico, de nível superior para quem está na faculdade (Lei 11.788/2008). A regra "nível igual ou maior atende" não vale para estágio: quem está na faculdade não faz estágio de nível médio nem técnico. O nível da vaga vem do texto ("Estágio de Nível Médio", "estudantes de ensino médio, técnico ou superior", "cursando graduação", "universitários"; o CIEE e a Cia de Talentos trazem o nível num campo, que o robô escreve na descrição); o da pessoa, de `escolaridade.nivel` (`medio_incompleto` = médio, `tecnico` = técnico, `superior_cursando` = superior). Vaga de outro nível é descartada; vaga que não diz o nível, ou pessoa que não está estudando, fica para a IA. **Vaga tirada pela pessoa** (2026-12-17): status escrito à mão que começa com "descart" (ex.: "descartada pela pessoa") tira a vaga das perguntas e das boas; a linha fica na lista com o status. **Semestre mínimo** (2026-12-17, decisão do usuário: só observação): estágio que pede "a partir do Nº semestre" (o CIEE informa; também "do 4º ao 8º período") ganha um alerta para conferir o semestre da pessoa, sem descarte nem pergunta, porque o perfil não guarda o semestre. Teste real (2026-12-17, para quem está na faculdade): saíram 4 estágios técnicos do CIEE e 2 processos da Cia de Talentos (médio e técnico).

**Nível igual ou maior atende** (2026-12-15): básico/noções < intermediário/médio < avançado < fluente/especialista. Quem tem um nível tem o requisito em qualquer nível igual ou menor; quem disse não ter um nível também não tem os acima dele.

**Curso específico** (2026-12-16, pelo script): requisito com curso de formação no nome ("Cursando Psicologia", "Graduação em Administração ou Economia", "Técnico em Logística", "Estudantes de Direito") é comparado com `escolaridade.curso` do perfil. O mesmo curso ("Administração" e "Administração de Empresas" contam como o mesmo) = **tem**. Outro curso = **não tem**, sem pergunta, salvo se a IA achou o curso pedido no currículo base (segundo curso, técnico). **Áreas afins/correlatas** (2026-12-17, decisão do usuário): o script decide pela classificação oficial do MEC, a **Cine Brasil 2018** do INEP (334 rótulos de cursos de graduação, extraídos do Apêndice C do manual do INEP para `dominio/cine_brasil.py`), no nível da **área específica** (3 dígitos do código, ex.: 032 Jornalismo e informação, 041 Negócios e administração, 061 TIC). Curso da pessoa na mesma área específica de um dos cursos pedidos = **tem**; todos os pedidos em outras áreas = **não tem** (ex.: Biblioteconomia, 032, não é correlata de Computação, 061, nem de engenharia, 071 a 073; é correlata de Jornalismo e Arquivologia); curso que não se acha na Cine Brasil = vale a leitura da IA. Nomes comuns em vagas que não são rótulos ("TI", "Ciências Contábeis", "RH", "Engenharias") ficam em `SINONIMOS` de `dominio/cursos.py`. Escolaridade genérica ("cursando ensino superior", "graduação em qualquer área") e curso livre ("curso de Excel") não entram na regra. Sem curso no perfil, vale a IA. A resposta da pessoa (`responder`) vale mais que a regra. **Curso obrigatório é requisito básico** (2026-12-17, decisão do usuário): se um curso específico obrigatório fica "não tem", a vaga é impossível e a nota vai a 0, sem perguntas (curso só desejável continua só tirando pontos).

**Soft skills** (2026-12-16): continuam como requisitos, mas não precisam de comprovação: se a vaga pede, contam como "tem" (não viram pergunta) e podem entrar no currículo sem exemplo inventado. Só ficam de fora se a pessoa disse que não tem. O leitor-vagas marca `comportamento: true`, e o script reconhece uma lista fixa (`COMPORTAMENTOS` em `dominio/nota.py`).

## 11. Login por pessoa (proposta, a decidir)

No Claude Code, quem abre a pasta vê todas as pessoas: "pessoa ativa" não protege nada. Para cada pessoa ver só o que é dela, é preciso um **site próprio** entre a pessoa e os arquivos:
- Python (Flask ou FastAPI), reaproveitando os mesmos scripts; senha guardada só como hash; o id da pessoa vem da sessão de login, nunca do endereço.
- Telas: enviar currículo, responder o formulário, ver vagas e perguntas, baixar currículos e mensagens, marcar o status das candidaturas. Um administrador cadastra as pessoas.
- IA: (1) o administrador roda `/setup`, `/triar` e `/apply` no Claude Code (mais simples, sem custo extra); ou (2) o site chama a API do Claude (automático, pago por uso).
- Onde roda: na rede de casa (simples) ou na internet (exige HTTPS e cuidado com a LGPD: avisar o que é guardado e permitir apagar).
- O isolamento real exige que só o site e o administrador acessem `pessoas/`.

Sugestão: terminar e testar as fases 1 a 4 primeiro; depois o site, começando pela opção 1 na rede de casa.

## 12. Como saber se funciona

- Zero informação inventada nos currículos (conferência manual dos 10 primeiros).
- Menos de 10 minutos para 5 vagas, do currículo ajustado à mensagem pronta.
- Tokens só nos três pontos de IA (perfilador, leitor-vagas, redator).
- Com menos de 1 resposta a cada 15 candidaturas, rever o currículo base e os cargos antes de aumentar o volume.

## 13. Riscos

- Bloqueio ou mudança de página: cada fonte é um módulo separado, e o link colado continua funcionando.
- Termos da Gupy e da 99jobs ("copiar ou duplicar"): risco aceito pelo usuário, reduzido pelos limites da seção 6; o script nunca usa login.
- Golpes: lista de palavras no script + marcação da IA; conferir CNPJ e site oficial.
- Regras rígidas descartando vagas boas: `descartadas.csv` sempre guarda o motivo.
- Login mal feito expor dados de outra pessoa: seguir a seção 11.
