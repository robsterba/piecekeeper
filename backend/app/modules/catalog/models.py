import uuid
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class Puzzle(Base):
    """Global puzzle catalog entry: one catalog row, many collection owners.

    Contributor provenance (source + workspace_id) is kept per the build plan
    §14 so future community/licensing terms can apply per entry.
    """

    __tablename__ = "puzzle"
    __table_args__ = (
        # Dedupe at rest (see migration 0002): one row per barcode.
        Index(
            "uq_puzzle_barcode",
            "barcode",
            unique=True,
            postgresql_where=sa.text("barcode IS NOT NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    barcode: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    brand: Mapped[str] = mapped_column(String(200), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    piece_count: Mapped[int] = mapped_column(Integer, nullable=False)
    artist: Mapped[str | None] = mapped_column(String(200), nullable=True)
    dimensions: Mapped[str | None] = mapped_column(String(100), nullable=True)
    image_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    source: Mapped[str] = mapped_column(String(16), nullable=False, default="user")
    verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # Phase 4 verification state: who confirmed a community entry and when.
    # NULL on unverified entries and on rows created before Phase 4.
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verified_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("user.id", ondelete="SET NULL"), nullable=True
    )
    # Provenance: which workspace contributed this catalog entry (§14).
    workspace_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("workspace.id", ondelete="SET NULL"), nullable=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class CatalogFlag(Base):
    """Moderation flag on a catalog entry (plan §12 Phase 4).

    Any authenticated user can flag; superusers triage via the flags list.
    One open flag per user per puzzle (unique constraint).
    """

    __tablename__ = "catalog_flag"
    __table_args__ = (sa.UniqueConstraint("puzzle_id", "user_id", name="uq_catalog_flag"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    puzzle_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("puzzle.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"), nullable=False
    )
    reason: Mapped[str] = mapped_column(sa.Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class BarcodeLookup(Base):
    """Provider-result cache: one row per scanned barcode (build plan §4).

    Records whether the configured providers already ran for a barcode so we
    never repeat external API calls. A positive result is written to the
    catalog itself (source="provider"); this row exists to negative-cache
    misses and to record which provider answered.
    """

    __tablename__ = "barcode_lookup"

    barcode: Mapped[str] = mapped_column(String(64), primary_key=True)
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    found: Mapped[bool] = mapped_column(Boolean, nullable=False)
    completed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
