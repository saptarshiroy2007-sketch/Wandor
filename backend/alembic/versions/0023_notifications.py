"""In-app notification centre: notifications table

Revision ID: 0023
Revises: 0022
Create Date: 2026-11-04

One new table, so the downgrade just drops it. recipient_id has no foreign key on purpose (it points at
teachers, students or institutes depending on recipient_role); services/cleanup.py removes a person's
rows when they are deleted.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None


def upgrade() -> None:
    tables = sa.inspect(op.get_bind()).get_table_names()
    if "notifications" in tables:  # tolerate a DB built from the current models (some migration tests do)
        return
    op.create_table(
        "notifications",
        sa.Column("id", postgresql.UUID(as_uuid=False), primary_key=True),
        sa.Column("recipient_role", sa.String(), nullable=False),
        sa.Column("recipient_id", postgresql.UUID(as_uuid=False), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("body", sa.Text(), nullable=True),
        sa.Column("link", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("read_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_notifications_recipient", "notifications", ["recipient_role", "recipient_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_notifications_recipient", table_name="notifications")
    op.drop_table("notifications")
