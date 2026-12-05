"""Shared fixtures: one session-scoped Postgres (testcontainers), Alembic-migrated,
one session-scoped event loop and API client. Tests never touch SQLite."""

import os

# Must be set before any app import (tests run without a .env).
os.environ.setdefault("JWT_SECRET", "test-secret-not-for-production")
os.environ.setdefault("REGISTRATION_MODE", "invite")

import pytest
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
from testcontainers.postgres import PostgresContainer

from alembic import command
from app.core.config import get_settings


def _async_url(container: PostgresContainer) -> str:
    url = container.get_connection_url()  # postgresql+psycopg2://...
    return url.replace("+psycopg2", "+asyncpg")


@pytest.fixture(scope="session")
def migrated_db():
    """Real Postgres via testcontainers, migrated to head once per session."""
    with PostgresContainer("postgres:16") as container:
        os.environ["DATABASE_URL"] = _async_url(container)
        get_settings.cache_clear()
        command.upgrade(Config("alembic.ini"), "head")
        yield container
        get_settings.cache_clear()


@pytest.fixture(scope="session")
def container_url(migrated_db):
    return _async_url(migrated_db)


@pytest.fixture
def app(container_url):
    from app.core.app import create_app

    return create_app()


@pytest.fixture
async def client(app):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


@pytest.fixture(scope="session")
async def api(migrated_db):
    """Session-wide client used by higher-level fixtures (the user cast)."""
    from app.core.app import create_app

    app = create_app()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


# ---- API helpers -----------------------------------------------------------

ADMIN_EMAIL = "admin@example.com"
ADMIN_PASSWORD = "correct-horse-battery"


@pytest.fixture(scope="session")
async def admin(api):
    """The first registered user: becomes the superuser (invite-mode bootstrap).

    Every registration test depends on this fixture, so ordering stays
    deterministic across the suite.
    """
    response = await register_user(api, ADMIN_EMAIL, ADMIN_PASSWORD)
    assert response.status_code == 201, response.text
    user = response.json()
    assert user["is_superuser"] is True
    return {
        "user": user,
        "tokens": await login(api, ADMIN_EMAIL, ADMIN_PASSWORD),
        "email": ADMIN_EMAIL,
        "password": ADMIN_PASSWORD,
    }


async def register_user(client, email: str, password: str, invite_token: str | None = None):
    body = {"email": email, "password": password}
    if invite_token:
        body["invite_token"] = invite_token
    return await client.post("/api/v1/auth/register", json=body)


async def login(client, email: str, password: str) -> dict:
    response = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return response.json()


def bearer(tokens: dict) -> dict:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


async def personal_workspace(client, tokens: dict) -> dict:
    response = await client.get("/api/v1/workspaces", headers=bearer(tokens))
    assert response.status_code == 200, response.text
    workspaces = response.json()
    mine = [w for w in workspaces if w["is_personal"]]
    assert len(mine) == 1, workspaces
    return mine[0]


async def create_invite(client, tokens: dict, workspace_id: str, role: str = "member") -> dict:
    response = await client.post(
        "/api/v1/invites",
        headers=bearer(tokens),
        json={"workspace_id": workspace_id, "role": role},
    )
    assert response.status_code == 201, response.text
    return response.json()


async def make_user(client, email: str, password: str, invite_token: str | None = None) -> dict:
    """Register + login; returns {'user': ..., 'tokens': ...}."""
    response = await register_user(client, email, password, invite_token)
    assert response.status_code == 201, response.text
    return {
        "user": response.json(),
        "tokens": await login(client, email, password),
        "email": email,
        "password": password,
    }
