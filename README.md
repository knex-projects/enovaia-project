## Como rodar

### Pré-requisitos
- Docker com Docker Compose
- uv: `curl -LsSf https://astral.sh/uv/install.sh | sh`

### Do clone aos testes
```bash
uv sync                    # instala o Python 3.12 e as bibliotecas do uv.lock
cp .env.example .env       # cria suas variáveis locais
docker compose up -d db    # sobe o Postgres com pgvector
uv run pytest              # roda os testes
```

### Verificações
```bash
uv run ruff check .
uv run ruff format --check .
docker compose ps          # o serviço db deve aparecer como "healthy"
```

### Problemas comuns
- **O teste falha logo após subir o banco:** espere o `healthy` em `docker compose ps`, ou suba com `docker compose up -d --wait db`.
- **Porta 5432 ocupada:** troque `POSTGRES_PORT` no `.env` e a porta no `DATABASE_URL`.
- **Extensão `vector` ausente:** o script só roda na primeira criação do banco. Rode `docker compose down -v` (apaga os dados locais) e suba de novo.
- **`docker` pede `sudo`:** rode `sudo usermod -aG docker $USER` e entre de novo na sessão.

### Como contribuir
- Uma branch por card, criada a partir da `develop`.
- Pull request sempre para a `develop`.
- A `main` só recebe as versões entregues.