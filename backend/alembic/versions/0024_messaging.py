"""B6 messaging: phone-alert switches, announcement priority, direct_messages

Revision ID: 0024
Revises: 0023
Create Date: 2026-11-05

 - institutes.phone_alerts_enabled / teachers.phone_alerts_enabled: default FALSE (phone messages cost money;
   only the platform admin switches them on).
 - announcements.priority: 'normal' | 'important', existing rows become 'normal'.
 - direct_messages: teacher -> one parent, and student -> teacher inquiries.
Nothing existing is altered or deleted. batch_alter_table so the downgrade also works on SQLite.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "0024"
down_revision = "0023"
branch_labels = None
depends_on = None


def _cols(table):
    return {c["name"] for c in sa.inspect(op.get_bind()).get_columns(table)}


def upgrade() -> None:
    # each step tolerates a DB built from the current models (some migration tests do)
    for table in ("institutes", "teachers"):
        if "phone_alerts_enabled" not in _cols(table):
            op.add_column(table, sa.Column("phone_alerts_enabled", sa.Boolean(), nullable=False, server_default=sa.false()))
    if "priority" not in _cols("announcements"):
        op.add_column("announcements", sa.Column("priority", sa.String(), nullable=False, server_default="normal"))
    if "direct_messages" not in sa.inspect(op.get_bind()).get_table_names():
        op.create_table(
            "direct_messages",
            sa.Column("id", postgresql.UUID(as_uuid=False), primary_key=True),
            sa.Column("institute_id", postgresql.UUID(as_uuid=False), sa.ForeignKey("institutes.id"), nullable=True),
            sa.Column("teacher_id", postgresql.UUID(as_uuid=False), sa.ForeignKey("teachers.id"), nullable=True),
            sa.Column("student_id", postgresql.UUID(as_uuid=False), sa.ForeignKey("students.id"), nullable=False),
            sa.Column("direction", sa.String(), nullable=False),
            sa.Column("sender_teacher_id", postgresql.UUID(as_uuid=False), sa.ForeignKey("teachers.id"), nullable=True),
            sa.Column("body", sa.Text(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
        )
        op.create_index("ix_direct_messages_institute_id", "direct_messages", ["institute_id"])
        op.create_index("ix_direct_messages_teacher_id", "direct_messages", ["teacher_id"])
        op.create_index("ix_direct_messages_student_id", "direct_messages", ["student_id"])


def downgrade() -> None:
    if "direct_messages" in sa.inspect(op.get_bind()).get_table_names():
        for ix in ("ix_direct_messages_student_id", "ix_direct_messages_teacher_id", "ix_direct_messages_institute_id"):
            op.drop_index(ix, table_name="direct_messages")
        op.drop_table("direct_messages")
    if "priority" in _cols("announcements"):
        with op.batch_alter_table("announcements") as batch:
            batch.drop_column("priority")
    for table in ("teachers", "institutes"):
        if "phone_alerts_enabled" in _cols(table):
            with op.batch_alter_table(table) as batch:
                batch.drop_column("phone_alerts_enabled")
