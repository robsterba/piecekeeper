# PieceKeeper: one image, two roles (api / worker). Build from repo root:
#   docker compose build

# ---- Stage 1: build the frontend ------------------------------------------
FROM node:22-alpine AS frontend-builder
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend ./
RUN npm run build

# ---- Stage 2: build the backend -------------------------------------------
FROM python:3.13-slim-bookworm AS backend-builder
COPY --from=ghcr.io/astral-sh/uv:0.11.26 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
WORKDIR /app
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY backend ./
RUN uv sync --frozen --no-dev

# ---- Stage 3: runtime -------------------------------------------------------
FROM python:3.13-slim-bookworm AS runtime
# Console scripts (procrastinate) don't get the cwd on sys.path; the app
# package lives at /app/app.
ENV PYTHONUNBUFFERED=1 PATH="/app/.venv/bin:$PATH" PYTHONPATH=/app
WORKDIR /app
COPY --from=backend-builder /app/.venv /app/.venv
COPY backend /app
COPY --from=frontend-builder /build/dist /app/static
COPY VERSION /app/VERSION
COPY docker-entrypoint.sh /app/docker-entrypoint.sh
RUN chmod +x /app/docker-entrypoint.sh
EXPOSE 8000
ENTRYPOINT ["/app/docker-entrypoint.sh"]
CMD ["api"]
