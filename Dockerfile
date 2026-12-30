FROM node:24-alpine AS web
WORKDIR /web
RUN corepack enable
COPY web/package.json web/pnpm-lock.yaml ./
RUN corepack prepare pnpm@10.34.5 --activate && pnpm install --frozen-lockfile
COPY web .
RUN pnpm build

FROM python:3.13-slim-bookworm AS deps
RUN pip install --no-cache-dir uv==0.11.31
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --extra trazas --no-install-project
COPY src src
RUN uv sync --locked --no-dev --extra trazas --no-editable

FROM python:3.13-slim-bookworm
WORKDIR /app
RUN useradd --system --no-create-home centinela
COPY --from=deps /app/.venv .venv
COPY --from=web /web/dist web/dist
ENV PATH=/app/.venv/bin:$PATH PYTHONUNBUFFERED=1
USER centinela
EXPOSE 8000
CMD ["sh", "-c", "exec uvicorn centinela.servidor:crear --factory --host 0.0.0.0 --port ${PORT:-8000}"]
