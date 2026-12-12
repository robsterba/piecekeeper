"""Async SQLite engine: one file, WAL, single writer (imports + cache inserts)."""

from pathlib import Path

from sqlalchemy import event
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import StaticPool

from app.models import Base

_engine: AsyncEngine | None = None
_sessions: async_sessionmaker[AsyncSession] | None = None


def _database_url(db_path: str) -> str:
    return f"sqlite+aiosqlite:///{db_path}"


def get_engine() -> AsyncEngine:
    """Lazily create the engine; db_path is read once per process."""
    global _engine
    if _engine is None:
        from app.config import get_settings

        db_path = get_settings().db_path
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        _engine = create_async_engine(
            _database_url(db_path),
            connect_args={"timeout": 30},
            # aiosqlite is single-connection anyway; StaticPool shares it
            poolclass=StaticPool,
        )

        @event.listens_for(_engine.sync_engine, "connect")
        def _tune(dbapi_connection, _record):  # type: ignore[no-untyped-def]
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA synchronous=NORMAL")
            cursor.execute("PRAGMA busy_timeout=30000")
            cursor.close()

    return _engine


def get_sessions() -> async_sessionmaker[AsyncSession]:
    global _sessions
    if _sessions is None:
        _sessions = async_sessionmaker(get_engine(), expire_on_commit=False)
    return _sessions


async def init_db() -> None:
    """Create tables on boot; safe to call repeatedly (e2e, tests)."""
    async with get_engine().begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
