# O que mudou em cada versão

A versão do JobFinder é a **data em que saiu** (ano.mês.dia, ex.: `2026.12.17`). Se sair mais de uma no mesmo dia, a segunda ganha `.2`, a terceira `.3`, e assim por diante. Para ver a versão instalada: `python jf.py --versao`.

A versão mais nova fica no topo. Cada versão tem uma marca no GitHub com o mesmo número.

## 2026.12.17

**Busca**
- Dois sites novos: **CIEE** (estágio e jovem aprendiz nas cidades aceitas) e **Cia de Talentos** (programas de estágio e trainee).
- Acabou o limite de uma busca por dia. Continuam a pausa de 5 segundos entre páginas, o respeito ao robots.txt e a parada quando o site bloqueia.

**Filtro e nota**
- Estágio só passa se for do nível que a pessoa está cursando (médio, técnico ou superior).
- "Áreas afins" agora seguem a lista oficial de cursos do MEC (Cine Brasil 2018, do INEP). Exemplo: Biblioteconomia é da mesma área de Jornalismo e Arquivologia, mas não de Computação nem de engenharia.
- Vaga que exige um curso específico diferente do da pessoa recebe nota 0, sem perguntas.
- O sistema só faz pergunta quando a resposta pode mudar o resultado: se nem com "sim" em tudo a vaga passaria de 60, ela não gera perguntas.

**Cadastro**
- O formulário pré-preenchido entende melhor o currículo: cidade e curso com travessão, "conclusão prevista" e o nível do idioma.
- Cidades, contratos e modalidades do formulário já valem como origem na conferência contra invenção.

**Organização**
- Versão pela data, num lugar só, e esta lista de mudanças.

## 2026.12.16

**Busca**
- Gupy mais completa: 100 vagas por pedido, busca por estado e o nome real da empresa.
- 99jobs com os filtros do próprio site (modalidade, estado, cidade, nível e vagas para PcD).
- A busca para de pedir páginas quando elas já trazem vagas antigas.

**Nota e perguntas**
- Nota de 0 a 100 (boa = acima de 60), no lugar das letras A a D.
- O script conduz o processo: `jf.py guia` diz o próximo passo e `jf.py perguntas` faz as perguntas no terminal.
- Curso pedido pela vaga comparado pelo script com o curso da pessoa.
- Soft skills pedidas pela vaga contam como "tem"; vagas exclusivas para PcD tratadas pelo perfil.

**Candidatura**
- O script monta as partes fixas do currículo (nome, contato, formação, idiomas); a IA escreve só o que muda por vaga.
- No máximo 2 rodadas do redator; depois, a pessoa decide.
- Acompanhamento: `enviada`, `retorno`, `pendentes` e rascunho de follow-up sem IA.

**Testes**
- Testado do cadastro ao DOCX com duas pessoas fictícias (6 candidaturas aprovadas).

## 2026.12.15

Primeira versão.
- **Cadastro:** pessoas, leitura de currículo (DOCX, PDF, texto), formulário e perfil.
- **Busca:** robôs da Gupy e da 99jobs, filtros e link colado.
- **Nota:** leitura das vagas pela IA, nota e perguntas sobre requisitos.
- **Candidatura:** currículo ajustado por vaga, conferência contra invenção e DOCX.
