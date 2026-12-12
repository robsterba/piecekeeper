# PieceKeeper lookup sidecar: same pattern as the main image but tiny —
# no frontend stage, one runtime role. Build from repo root:
#   docker compose --profile lookup build

FROM python:3.13-slim-bookworm AS builder
COPY --from=ghcr.io/astral-sh/uv:0.11.26 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
WORKDIR /app
COPY lookup/pyproject.toml lookup/uv.lock ./
RUN uv sync --frozen --no-dev
COPY lookup/app ./app

FROM python:3.13-slim-bookworm AS runtime
ENV PYTHONUNBUFFERED=1 PATH="/app/.venv/bin:$PATH" PYTHONPATH=/app
WORKDIR /app
COPY --from=builder /app/.venv /app/.venv
COPY --from=builder /app/app /app/app
COPY lookup/fixtures /app/fixtures
# COPY keeps source file modes; a private checkout must still yield a
# readable runtime for the non-root user.
RUN chmod -R a+rX /app/app /app/fixtures
RUN useradd --system --create-home lookup && mkdir -p /data && chown lookup:lookup /data
USER lookup
VOLUME /data
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
