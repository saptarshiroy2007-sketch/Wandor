"""Roles plan: remove teachers.is_owner

Revision ID: 0022
Revises: 0021
Create Date: 2026-11-03

is_owner was a hidden second admin (it bypassed batch assignments). Real power now lives only in
the institute-admin login. Existing rows stay safe: a former owner-teacher simply becomes a normal
institute teacher; the institute admin must assign them batches (until then they see no batches).
No row is deleted or otherwise altered. batch_alter_table so it also works on SQLite.
"""
from alembic import op
import sqlalchemy as sa


revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None


def upgrade() -> None:
    cols = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("teachers")}
    if "is_owner" in cols:  # tolerate a DB built from the current models (some migration tests do)
        with op.batch_alter_table("teachers") as batch:
            batch.drop_column("is_owner")


def downgrade() -> None:
    cols = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("teachers")}
    if "is_owner" not in cols:
      with op.batch_alter_table("teachers") as batch:
        batch.add_column(sa.Column("is_owner", sa.Boolean(), server_default=sa.false()))
