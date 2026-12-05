"""Phase 3: speed-solve timers (server-authoritative event streams)

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-05
"""

# Hand-written migration: line length is not enforced here.
# ruff: noqa: E501

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table(
        "timer",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "item_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("collection_item.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("user.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("status IN ('running', 'paused', 'finished')", name="ck_timer_status"),
    )
    op.create_index(op.f("ix_timer_item_id"), "timer", ["item_id"])
    op.create_table(
        "timer_event",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "timer_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("timer.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("event_type", sa.String(length=16), nullable=False),
        sa.Column(
            "occurred_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint(
            "event_type IN ('start', 'pause', 'resume', 'stop')",
            name="ck_timer_event_type",
        ),
    )
    op.create_index(op.f("ix_timer_event_timer_id"), "timer_event", ["timer_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_timer_event_timer_id"), table_name="timer_event")
    op.drop_table("timer_event")
    op.drop_index(op.f("ix_timer_item_id"), table_name="timer")
    op.drop_table("timer")
