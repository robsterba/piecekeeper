"""Household catalog (build brief: family-catalog): user display names and
per-membership stats sharing.

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-08
"""

# Hand-written migration: line length is not enforced here.
# ruff: noqa: E501

import sqlalchemy as sa

from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    # Household "completed by" chips need a name, not an email. Nullable:
    # read paths fall back to the email local-part until the user sets one.
    op.add_column("user", sa.Column("display_name", sa.String(length=80), nullable=True))
    # Opt-in per membership: while true, this member's completions, times,
    # stats, and speed data are visible to the workspace's other members.
    op.add_column(
        "membership",
        sa.Column(
            "share_stats",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )


def downgrade() -> None:
    op.drop_column("membership", "share_stats")
    op.drop_column("user", "display_name")
