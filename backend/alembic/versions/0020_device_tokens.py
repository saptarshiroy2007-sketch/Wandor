"""Device tokens for push notifications

Revision ID: 0020
Revises: 0019
Create Date: 2026-10-26

device_tokens: one row per phone registered for push. Polymorphic owner (role + subject_id), no FK.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "device_tokens",
        sa.Column("id", postgresql.UUID(as_uuid=False), primary_key=True),
        sa.Column("role", sa.String(), nullable=False),
        sa.Column("subject_id", postgresql.UUID(as_uuid=False), nullable=False),
        sa.Column("token", sa.String(), nullable=False),
        sa.Column("platform", sa.String(), nullable=False, server_default="android"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("token", name="uq_device_tokens_token"),
    )
    op.create_index("ix_device_tokens_subject_id", "device_tokens", ["subject_id"])


def downgrade() -> None:
    op.drop_index("ix_device_tokens_subject_id", table_name="device_tokens")
    op.drop_table("device_tokens")
