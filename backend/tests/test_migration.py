"""Migration tests: Alembic up/down/up on a fresh database in the same container."""

import os
from urllib.parse import urlparse

import psycopg
import pytest
from alembic.config import Config

from alembic import command
from app.core.config import get_settings


def _container_parts(container) -> tuple[str, int, str, str]:
    url = urlparse(container.get_connection_url())
    return url.hostname, url.port, url.username, url.password or ""


def _psycopg_connect(container, dbname: str):
    host, port, user, password = _container_parts(container)
    return psycopg.connect(
        f"host={host} port={port} user={user} password={password} dbname={dbname}"
    )


def _public_tables(conn) -> set[str]:
    with conn.cursor() as cursor:
        cursor.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
        return {row[0] for row in cursor.fetchall()}


@pytest.fixture
def migration_db(migrated_db):
    """A separate, empty database for exercising upgrade/downgrade."""
    with _psycopg_connect(migrated_db, "postgres") as conn:
        conn.autocommit = True
        with conn.cursor() as cursor:
            cursor.execute("DROP DATABASE IF EXISTS migration_test")
            cursor.execute("CREATE DATABASE migration_test")
    yield
    with _psycopg_connect(migrated_db, "postgres") as conn:
        conn.autocommit = True
        with conn.cursor() as cursor:
            cursor.execute("DROP DATABASE IF EXISTS migration_test")


def _set_database_url(container, dbname: str) -> None:
    url = container.get_connection_url()
    parsed = urlparse(url)
    os.environ["DATABASE_URL"] = (
        f"postgresql+asyncpg://{parsed.username}:{parsed.password}"
        f"@{parsed.hostname}:{parsed.port}/{dbname}"
    )
    get_settings.cache_clear()


def test_upgrade_downgrade_upgrade(migrated_db, migration_db):
    _set_database_url(migrated_db, "migration_test")
    try:
        config = Config("alembic.ini")

        command.upgrade(config, "head")
        with _psycopg_connect(migrated_db, "migration_test") as conn:
            tables = _public_tables(conn)
            assert "user" in tables
            assert "workspace" in tables
            assert "membership" in tables
            assert "invite" in tables
            assert "refresh_token" in tables
            assert "procrastinate_jobs" in tables
            with conn.cursor() as cursor:
                cursor.execute('SELECT count(*) FROM "user"')
                assert cursor.fetchone()[0] == 0

        command.downgrade(config, "base")
        with _psycopg_connect(migrated_db, "migration_test") as conn:
            tables = _public_tables(conn)
            assert "user" not in tables
            assert "procrastinate_jobs" not in tables

        command.upgrade(config, "head")
        with _psycopg_connect(migrated_db, "migration_test") as conn:
            assert "user" in _public_tables(conn)
    finally:
        get_settings.cache_clear()
        os.environ["DATABASE_URL"] = migrated_db.get_connection_url().replace(
            "+psycopg2", "+asyncpg"
        )
        get_settings.cache_clear()
