"""Phase 5: recommendation narrative cache (plan §12)

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-05
"""

# Hand-written migration: line length is not enforced here.
# ruff: noqa: E501

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    # One cached LLM narrative per user (plan §12 Phase 5); empty by default —
    # the worker upserts rows only when a narrative provider is configured.
    op.create_table(
        "recommendation_narrative",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("user.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("model", sa.String(length=64), nullable=False),
        sa.Column(
            "computed_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_table("recommendation_narrative")
