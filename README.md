# enovaia

Projeto Energisa - Equipe I. Indicação de OBFs a partir de dispositivos de decisões judiciais.

## Como rodar

### Pré-requisitos

- Docker com Docker Compose
- [uv](https://docs.astral.sh/uv/getting-started/installation/)

### Do clone aos testes

```bash
uv sync
cp .env.example .env
docker compose up -d --build --wait
uv run pytest
```

A API fica em `http://localhost:8000` e responde em `/health`.

### Dados

Planilhas e decisões são confidenciais. Ficam na pasta `data/`, que não entra no git. Para rodar com os dados reais, copie para lá:

- `enovaia-500-casos.xlsx`: a planilha da Energisa;
- `split.json`: a divisão fixa entre desenvolvimento e teste, feita por processo.

Os testes automáticos não usam esses arquivos.

## Como contribuir

- Uma branch por card, criada a partir da `develop`, com prefixo do tipo: `feat/`, `fix/`, `chore/`, `docs/`, `test/`, `refactor/`.
- Pull request sempre para a `develop`. A `main` só recebe as versões entregues.
- Mensagens de commit no padrão Conventional Commits, em português: `tipo(escopo): descrição`.
- Código em inglês, seguindo as convenções do Python (PEP 8). Documentação em português.
- Antes de abrir o pull request, rode as mesmas verificações do CI:

```bash
uv sync --locked
uv run ruff check .
uv run ruff format --check .
uv run pytest
```
