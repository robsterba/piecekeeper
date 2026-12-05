"""Phase 2: barcode lookup cache + completion photos

Revision ID: 0003
Revises: 0002
Create Date: 2025-12-27
"""

# Hand-written migration: line length is not enforced here.
# ruff: noqa: E501

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table(
        "barcode_lookup",
        sa.Column("barcode", sa.String(length=64), primary_key=True),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("found", sa.Boolean(), nullable=False),
        sa.Column(
            "completed_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_table(
        "photo",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "completion_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("completion.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("object_key", sa.String(length=500), nullable=False),
        sa.Column("content_type", sa.String(length=64), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index(op.f("ix_photo_completion_id"), "photo", ["completion_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_photo_completion_id"), table_name="photo")
    op.drop_table("photo")
    op.drop_table("barcode_lookup")
