FROM python:3.14-slim

COPY --from=ghcr.io/astral-sh/uv:0.13 /uv /bin/uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PATH="/app/.venv/bin:$PATH"

WORKDIR /app

COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev

COPY enovaia ./enovaia
COPY frontend ./frontend

EXPOSE 8000

CMD ["uvicorn", "enovaia.api:app", "--host", "0.0.0.0", "--port", "8000"]
