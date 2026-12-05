"""Baseline: users, workspaces, memberships, invites, refresh tokens, procrastinate schema

Revision ID: 0001
Revises:
Create Date: 2025-12-04
"""

# Hand-written migration with SQL DDL: line length is not enforced here.
# ruff: noqa: E501
import re
from collections.abc import Sequence

import sqlalchemy as sa
from procrastinate.schema import SchemaManager
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _split_statements(sql: str) -> list[str]:
    """Split a SQL script on ';', aware of -- comments, $$/$tag$ blocks and quotes.

    SQLAlchemy's asyncpg driver prepares each statement, so multi-command
    scripts (like procrastinate's schema) must be executed one by one.
    """

    def skip_dollar_block(i: int) -> int:
        match = re.match(r"\$[^$]*\$", sql[i:])
        assert match is not None
        tag = match.group(0)
        end = sql.find(tag, i + len(tag))
        end = len(sql) if end == -1 else end + len(tag)
        return end

    def skip_quoted(i: int, quote: str) -> int:
        j = i + 1
        while j < len(sql):
            if sql[j] == quote:
                if j + 1 < len(sql) and sql[j + 1] == quote:  # doubled quote escape
                    j += 2
                    continue
                return j + 1
            j += 1
        return len(sql)

    statements: list[str] = []
    current: list[str] = []
    i = 0
    while i < len(sql):
        if sql.startswith("--", i):
            j = sql.find("\n", i)
            j = len(sql) if j == -1 else j
            current.append(sql[i:j])
            i = j
        elif sql[i] == "$":
            j = skip_dollar_block(i)
            current.append(sql[i:j])
            i = j
        elif sql[i] in ("'", '"'):
            j = skip_quoted(i, sql[i])
            current.append(sql[i:j])
            i = j
        elif sql[i] == ";":
            statement = "".join(current).strip()
            if statement:
                statements.append(statement)
            current = []
            i += 1
        else:
            current.append(sql[i])
            i += 1
    tail = "".join(current).strip()
    if tail:
        statements.append(tail)
    return statements


def upgrade() -> None:
    op.create_table(
        "user",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("hashed_password", sa.String(length=1024), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("is_superuser", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("is_verified", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index(op.f("ix_user_email"), "user", ["email"], unique=True)

    op.create_table(
        "workspace",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("is_personal", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column(
            "created_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("user.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )

    op.create_table(
        "membership",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "workspace_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("workspace.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("user.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("role", sa.String(length=16), nullable=False, server_default=sa.text("'member'")),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint("role IN ('owner', 'member')", name="ck_membership_role"),
        sa.UniqueConstraint("workspace_id", "user_id", name="uq_membership_workspace_user"),
    )
    op.create_index(op.f("ix_membership_workspace_id"), "membership", ["workspace_id"])
    op.create_index(op.f("ix_membership_user_id"), "membership", ["user_id"])

    op.create_table(
        "invite",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "workspace_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("workspace.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("role", sa.String(length=16), nullable=False, server_default=sa.text("'member'")),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column(
            "created_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("user.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "used_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("user.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.CheckConstraint("role IN ('owner', 'member')", name="ck_invite_role"),
    )
    op.create_index(op.f("ix_invite_workspace_id"), "invite", ["workspace_id"])
    op.create_index(op.f("ix_invite_token_hash"), "invite", ["token_hash"], unique=True)

    op.create_table(
        "refresh_token",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("user.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(op.f("ix_refresh_token_user_id"), "refresh_token", ["user_id"])
    op.create_index(
        op.f("ix_refresh_token_token_hash"), "refresh_token", ["token_hash"], unique=True
    )

    # Postgres-backed task queue schema (worker role). Versioned by our alembic
    # revisions; revisit when procrastinate major versions change their schema.
    for statement in _split_statements(SchemaManager.get_schema()):
        op.execute(statement)


def downgrade() -> None:
    # procrastinate objects (drop tables first: CASCADE removes triggers/indexes)
    op.execute(
        "DROP TABLE IF EXISTS procrastinate_jobs, procrastinate_events, "
        "procrastinate_periodic_defers, procrastinate_workers CASCADE"
    )
    # Drop every procrastinate function by its exact signature (their argument
    # lists change across versions; a static list is brittle).
    op.execute(
        """
        DO $$
        DECLARE
            fn record;
        BEGIN
            FOR fn IN
                SELECT p.oid::regprocedure::text AS sig
                FROM pg_proc p
                JOIN pg_namespace n ON n.oid = p.pronamespace
                WHERE n.nspname = 'public' AND p.proname LIKE 'procrastinate%'
            LOOP
                EXECUTE format('DROP FUNCTION IF EXISTS %s', fn.sig);
            END LOOP;
        END;
        $$;
        """
    )
    op.execute(
        "DROP TYPE IF EXISTS procrastinate_job_status, procrastinate_job_event_type, "
        "procrastinate_lock_mode, procrastinate_job_to_defer_v2 CASCADE"
    )

    op.drop_table("refresh_token")
    op.drop_table("invite")
    op.drop_table("membership")
    op.drop_table("workspace")
    op.drop_index(op.f("ix_user_email"), table_name="user")
    op.drop_table("user")
