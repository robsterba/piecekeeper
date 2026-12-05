"""Phase 1: puzzle catalog, collection items, tags, completions

Revision ID: 0002
Revises: 0001
Create Date: 2025-12-05
"""

# Hand-written migration: line length is not enforced here.
# ruff: noqa: E501

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table(
        "puzzle",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("barcode", sa.String(length=64), nullable=True),
        sa.Column("brand", sa.String(length=200), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("piece_count", sa.Integer(), nullable=False),
        sa.Column("artist", sa.String(length=200), nullable=True),
        sa.Column("dimensions", sa.String(length=100), nullable=True),
        sa.Column("image_url", sa.String(length=1000), nullable=True),
        sa.Column("source", sa.String(length=16), nullable=False, server_default=sa.text("'user'")),
        sa.Column("verified", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column(
            "workspace_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("workspace.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index(op.f("ix_puzzle_barcode"), "puzzle", ["barcode"])
    # Dedupe at rest: one catalog row per barcode (first write wins; service
    # handles the insert race by falling back to the existing row).
    op.create_index(
        "uq_puzzle_barcode",
        "puzzle",
        ["barcode"],
        unique=True,
        postgresql_where=sa.text("barcode IS NOT NULL"),
    )
    op.create_index("ix_puzzle_workspace_id", "puzzle", ["workspace_id"])

    op.create_table(
        "collection_item",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "workspace_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("workspace.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "puzzle_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("puzzle.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "status", sa.String(length=16), nullable=False, server_default=sa.text("'unopened'")
        ),
        sa.Column("storage_location", sa.String(length=200), nullable=True),
        sa.Column("missing_pieces", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("difficulty_rating", sa.Integer(), nullable=True),
        sa.Column("borrower", sa.String(length=200), nullable=True),
        sa.Column("lent_out_at", sa.Date(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint(
            "status IN ('unopened', 'in_progress', 'completed', 'lent_out', 'traded_away', 'wishlist')",
            name="ck_collection_item_status",
        ),
        sa.CheckConstraint("missing_pieces >= 0", name="ck_collection_item_missing_pieces"),
        sa.CheckConstraint(
            "(status = 'lent_out') = (borrower IS NOT NULL)",
            name="ck_collection_item_borrower_with_lent_out",
        ),
        sa.CheckConstraint(
            "difficulty_rating IS NULL OR difficulty_rating BETWEEN 1 AND 5",
            name="ck_collection_item_difficulty_rating",
        ),
    )
    op.create_index(op.f("ix_collection_item_workspace_id"), "collection_item", ["workspace_id"])
    op.create_index(op.f("ix_collection_item_puzzle_id"), "collection_item", ["puzzle_id"])

    op.create_table(
        "tag",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "workspace_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("workspace.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=60), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("workspace_id", "name", name="uq_tag_workspace_name"),
    )
    op.create_index(op.f("ix_tag_workspace_id"), "tag", ["workspace_id"])

    op.create_table(
        "tag_link",
        sa.Column(
            "tag_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tag.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "item_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("collection_item.id", ondelete="CASCADE"),
            primary_key=True,
        ),
    )
    op.create_index(op.f("ix_tag_link_item_id"), "tag_link", ["item_id"])

    op.create_table(
        "completion",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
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
        sa.Column("finished_at", sa.Date(), nullable=False),
        sa.Column("active_seconds", sa.Integer(), nullable=False),
        sa.Column("mode", sa.String(length=16), nullable=False, server_default=sa.text("'casual'")),
        sa.Column("group_size", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint("active_seconds >= 0", name="ck_completion_active_seconds"),
        sa.CheckConstraint("group_size >= 1", name="ck_completion_group_size"),
        sa.CheckConstraint(
            "mode IN ('casual', 'speed', 'competition')",
            name="ck_completion_mode",
        ),
    )
    op.create_index(op.f("ix_completion_item_id"), "completion", ["item_id"])
    op.create_index("ix_completion_finished_at", "completion", ["finished_at"])


def downgrade() -> None:
    op.drop_index("ix_completion_finished_at", table_name="completion")
    op.drop_table("completion")
    op.drop_table("tag_link")
    op.drop_table("tag")
    op.drop_table("collection_item")
    op.drop_index(op.f("ix_puzzle_workspace_id"), table_name="puzzle")
    op.drop_index("uq_puzzle_barcode", table_name="puzzle")
    op.drop_index(op.f("ix_puzzle_barcode"), table_name="puzzle")
    op.drop_table("puzzle")
