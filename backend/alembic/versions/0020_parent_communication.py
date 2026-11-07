"""Announcements and parent requests (message teacher / request PTM)

Revision ID: 0020
Revises: 0019
Create Date: 2026-11-02

- announcements: teacher -> parents notices, optionally for one batch.
- parent_requests: parent -> teacher messages and PTM requests, with status and an optional reply.
Both are new tables, so the downgrade just drops them.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None


def _uuid():
    return postgresql.UUID(as_uuid=False)


def upgrade() -> None:
    op.create_table(
        "announcements",
        sa.Column("id", _uuid(), primary_key=True),
        sa.Column("institute_id", _uuid(), sa.ForeignKey("institutes.id"), nullable=True),
        sa.Column("teacher_id", _uuid(), sa.ForeignKey("teachers.id"), nullable=True),
        sa.Column("batch_id", _uuid(), sa.ForeignKey("batches.id", ondelete="SET NULL"), nullable=True),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_announcements_institute_id", "announcements", ["institute_id"])
    op.create_index("ix_announcements_teacher_id", "announcements", ["teacher_id"])
    op.create_table(
        "parent_requests",
        sa.Column("id", _uuid(), primary_key=True),
        sa.Column("institute_id", _uuid(), sa.ForeignKey("institutes.id"), nullable=True),
        sa.Column("teacher_id", _uuid(), sa.ForeignKey("teachers.id"), nullable=True),
        sa.Column("student_id", _uuid(), sa.ForeignKey("students.id"), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("subject", sa.String(), nullable=True),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("preferred_time", sa.String(), nullable=True),
        sa.Column("status", sa.String(), nullable=False, server_default="new"),
        sa.Column("reply", sa.Text(), nullable=True),
        sa.Column("replied_at", sa.DateTime(), nullable=True),
        sa.Column("replied_by_teacher_id", _uuid(), sa.ForeignKey("teachers.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_parent_requests_institute_id", "parent_requests", ["institute_id"])
    op.create_index("ix_parent_requests_teacher_id", "parent_requests", ["teacher_id"])
    op.create_index("ix_parent_requests_student_id", "parent_requests", ["student_id"])


def downgrade() -> None:
    op.drop_table("parent_requests")
    op.drop_table("announcements")
