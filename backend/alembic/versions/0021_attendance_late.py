"""Attendance: a late mark

Revision ID: 0021
Revises: 0020
Create Date: 2026-11-03

attendance_records.late: the student attended but arrived late. Always together with present=TRUE, so
every existing attendance % is unchanged. Existing rows default to FALSE.
"""
from alembic import op
import sqlalchemy as sa


revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("attendance_records", sa.Column("late", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    op.drop_column("attendance_records", "late")
