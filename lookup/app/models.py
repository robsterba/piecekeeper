"""Corpus and negative-cache tables (SQLAlchemy 2.0, SQLite)."""

from datetime import UTC, datetime

from sqlalchemy import Integer, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def _utcnow() -> datetime:
    """Naive UTC (SQLite drops tzinfo on the round trip; compare like-for-like)."""
    return datetime.now(UTC).replace(tzinfo=None)


class Base(DeclarativeBase):
    pass


class Corpus(Base):
    """One barcode -> what we know about it. Every source lands here.

    The corpus is the growing community cache: bulk imports (Uhtt), upstream
    API hits (upcitemdb), and later seeding crawls all upsert into this table,
    so lookups never repeat an upstream call.
    """

    __tablename__ = "corpus"

    barcode: Mapped[str] = mapped_column(String(64), primary_key=True)
    brand: Mapped[str] = mapped_column(String(255), default="")
    title: Mapped[str] = mapped_column(String(512), default="")
    piece_count: Mapped[int] = mapped_column(Integer, default=0)
    artist: Mapped[str | None] = mapped_column(String(255), nullable=True)
    dimensions: Mapped[str | None] = mapped_column(String(255), nullable=True)
    image_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    source: Mapped[str] = mapped_column(String(32), default="import")
    updated_at: Mapped[datetime] = mapped_column(default=_utcnow, onupdate=_utcnow)


class Miss(Base):
    """A barcode the upstreams could not answer, and when we last asked.

    The TTL keeps the free-tier quota from burning on repeat scans; after it
    expires the next scan asks upstream again (the corpus may have grown).
    """

    __tablename__ = "misses"

    barcode: Mapped[str] = mapped_column(String(64), primary_key=True)
    at: Mapped[datetime] = mapped_column(default=_utcnow, onupdate=_utcnow)
