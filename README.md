# PieceKeeper

Self-hosted, Docker-containerized web app for jigsaw puzzle collectors: track the
collection, log completions, time solves, and share a community puzzle catalog.

- Build plan: [piecekeeper-jigsaw-puzzle-collection-app-build-plan.md](./piecekeeper-jigsaw-puzzle-collection-app-build-plan.md)
- Theme spec: [style.md](./style.md) (source of truth for all UI)

Stack: Python 3.12+ / FastAPI, PostgreSQL (only), SQLAlchemy 2.0 + Alembic,
React 18 + Vite PWA (TypeScript), one Docker image with two roles (api/worker).

## Quick start (dev stack)

```bash
cp .env.example .env        # edit secrets
docker compose up --build   # app on http://localhost:8080
```

First registration becomes the superuser (invite mode). Subsequent users join
by invite only (`REGISTRATION_MODE=invite`).

## Repository layout

```
backend/   FastAPI app (core/ + modules/), Alembic migrations, tests
frontend/  React 18 + Vite TypeScript PWA shell
e2e/       Playwright end-to-end tests
VERSION    Single source of truth for the app version (semver, no v prefix)
```

Detailed developer setup is documented at the bottom of this file.
