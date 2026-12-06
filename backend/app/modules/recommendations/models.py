"""Recommendations models: the narrative cache (plan §12 Phase 5)."""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class RecommendationNarrative(Base):
    """Cached LLM narrative for a user's ideas (plan §12 Phase 5).

    One row per user. The worker upserts it when a completion is logged and an
    LLM provider is configured; with no provider configured it stays empty and
    the recommendations endpoint serves heuristic reasons alone.
    """

    __tablename__ = "recommendation_narrative"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    text: Mapped[str] = mapped_column(Text, nullable=False)
    model: Mapped[str] = mapped_column(String(64), nullable=False)
    computed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
