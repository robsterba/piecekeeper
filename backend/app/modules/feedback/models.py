import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base

FEEDBACK_KINDS = ("bug", "idea", "question")


class Feedback(Base):
    """User-submitted feedback and suggestions.

    Self-hosted mechanism: rows stay in the instance database and
    superusers review them in Settings — no external service.
    """

    __tablename__ = "feedback"
    __table_args__ = (
        CheckConstraint("kind IN ('bug', 'idea', 'question')", name="ck_feedback_kind"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"), nullable=False, index=True
    )
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
