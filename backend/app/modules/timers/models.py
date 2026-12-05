import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base

TIMER_RUNNING = "running"
TIMER_PAUSED = "paused"
TIMER_FINISHED = "finished"

TIMER_EVENT_START = "start"
TIMER_EVENT_PAUSE = "pause"
TIMER_EVENT_RESUME = "resume"
TIMER_EVENT_STOP = "stop"


class Timer(Base):
    """One speed-solve timing session on a collection item (plan §7).

    The client only posts events; every timestamp is written by the server
    (plan §13: never trust client clocks), and active time is always computed
    from the event stream, never accumulated by the client. A paused timer
    survives app switches and multi-day sittings: paused intervals do not
    count, so a solve may span many evenings (§7 multi-session).
    """

    __tablename__ = "timer"
    __table_args__ = (
        CheckConstraint("status IN ('running', 'paused', 'finished')", name="ck_timer_status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    item_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("collection_item.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False, default=TIMER_RUNNING)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class TimerEvent(Base):
    """One server-timestamped event in a timer's stream (plan §7)."""

    __tablename__ = "timer_event"
    __table_args__ = (
        CheckConstraint(
            "event_type IN ('start', 'pause', 'resume', 'stop')",
            name="ck_timer_event_type",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    timer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("timer.id", ondelete="CASCADE"), nullable=False, index=True
    )
    event_type: Mapped[str] = mapped_column(String(16), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
