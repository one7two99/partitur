# syntax=docker/dockerfile:1
# --- Stufe 1: Frontend bauen --------------------------------------------------
FROM node:22.21.1-alpine3.22 AS frontend
WORKDIR /src
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# --- Stufe 2: schlankes Python-Runtime-Image ----------------------------------
FROM python:3.12.12-slim-bookworm AS runtime
COPY --from=ghcr.io/astral-sh/uv:0.11.24 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY backend ./backend
RUN uv sync --frozen --no-dev --no-editable && rm /usr/local/bin/uv
COPY profiles ./profiles
COPY config ./config
COPY schemas ./schemas
COPY --from=frontend /src/dist ./frontend/dist

ENV PATH=/opt/venv/bin:$PATH \
    PARTITUR_HOME=/app \
    PARTITUR_DATA=/data \
    PARTITUR_STATIC=/app/frontend/dist
USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=3)"]
ENTRYPOINT ["partitur"]
CMD ["serve", "--bind", "0.0.0.0", "--port", "8000"]
