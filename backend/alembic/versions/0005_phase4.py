"""Phase 4: community catalog verification, moderation, and share links

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-07
"""

# Hand-written migration: line length is not enforced here.
# ruff: noqa: E501

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    # Community verification state (plan §12): who confirmed an entry and when.
    op.add_column("puzzle", sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "puzzle",
        sa.Column(
            "verified_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("user.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )

    op.create_table(
        "catalog_flag",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "puzzle_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("puzzle.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("user.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("puzzle_id", "user_id", name="uq_catalog_flag"),
    )
    op.create_index("ix_catalog_flag_puzzle_id", "catalog_flag", ["puzzle_id"])

    op.create_table(
        "share_link",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("token", sa.String(length=64), nullable=False, unique=True),
        sa.Column(
            "workspace_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("workspace.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column(
            "created_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("user.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("kind IN ('collection', 'stats')", name="ck_share_link_kind"),
    )
    op.create_index("ix_share_link_workspace_id", "share_link", ["workspace_id"])


def downgrade() -> None:
    op.drop_index("ix_share_link_workspace_id", table_name="share_link")
    op.drop_table("share_link")
    op.drop_index("ix_catalog_flag_puzzle_id", table_name="catalog_flag")
    op.drop_table("catalog_flag")
    op.drop_column("puzzle", "verified_by_user_id")
    op.drop_column("puzzle", "verified_at")
