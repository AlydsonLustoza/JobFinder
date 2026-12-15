# JobFinder

Busca de emprego assistida para várias pessoas: lê o currículo, busca vagas e prepara currículos e mensagens para cada vaga. O envio das candidaturas é sempre manual.

- Regras do projeto e padrões de código: [CLAUDE.md](CLAUDE.md)
- Plano completo: [PLANO-busca-emprego.md](PLANO-busca-emprego.md)

## Como rodar

Requisitos: Python 3.12+ e [uv](https://docs.astral.sh/uv/).

```
python -m uv sync              # cria o .venv com as dependências fixadas no uv.lock
python jf.py lista             # ou: python -m uv run jf lista
python jf.py novo "Nome Completo"
python jf.py buscar            # busca vagas para a pessoa ativa (Gupy e 99jobs)
```

## Verificações

```
python -m uv run ruff format .
python -m uv run ruff check .
python -m uv run mypy
python -m uv run pytest
python -m uv run bandit -q -c pyproject.toml -r src
python -m uv run pip-audit
```

## Privacidade

Os dados das pessoas ficam em `pessoas/`, que nunca vai para o git (`.gitignore`).
