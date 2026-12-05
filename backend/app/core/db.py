from collections.abc import AsyncIterator
from functools import lru_cache

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.core.config import get_settings


class Base(DeclarativeBase):
    """Declarative base for all app modules."""


@lru_cache
def _engine(url: str) -> AsyncEngine:
    return create_async_engine(url, pool_pre_ping=True)


@lru_cache
def _session_factory(url: str) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(_engine(url), expire_on_commit=False)


def get_engine() -> AsyncEngine:
    return _engine(get_settings().database_url)


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    return _session_factory(get_settings().database_url)


async def get_session() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency: one session per request."""
    async with get_session_factory()() as session:
        yield session
