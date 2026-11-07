"""auth_lockouts: per-phone wrong-guess counter for parent PINs and student logins

Revision ID: 0025
Revises: 0024
Create Date: 2026-11-06

Adds one new table. Nothing existing is altered or deleted; downgrade just drops it.
Tolerates a DB already built from the current models (some migration tests, and SQLite dev DBs, are).
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "0025"
down_revision = "0024"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if "auth_lockouts" in sa.inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        "auth_lockouts",
        sa.Column("id", postgresql.UUID(as_uuid=False), primary_key=True),
        sa.Column("scope", sa.String(), nullable=False),
        sa.Column("key", sa.String(), nullable=False),
        sa.Column("failures", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("window_started_at", sa.DateTime(), nullable=False),
        sa.Column("locked_until", sa.DateTime(), nullable=True),
        sa.Column("lock_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("scope", "key", name="uq_auth_lockouts_scope_key"),
    )


def downgrade() -> None:
    if "auth_lockouts" in sa.inspect(op.get_bind()).get_table_names():
        op.drop_table("auth_lockouts")
