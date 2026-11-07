"""Migration 0023 creates the notifications table (+ its index) and leaves every other row alone.

Run from backend/:   python -m pytest tests/test_migration_0023.py -q
SQLite only. DB is built from the models, notifications is dropped (the pre-0023 shape), the DB is
stamped 0022 and upgraded; then downgrade / re-upgrade are checked.
"""
import os
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
DB = Path(tempfile.mkdtemp()) / "mig23.db"
ENV = {**os.environ, "DATABASE_URL": f"sqlite:///{DB}", "JWT_SECRET": "x"}


def _alembic(*args):
    r = subprocess.run([sys.executable, "-m", "alembic", *args], cwd=BACKEND, env=ENV, capture_output=True, text=True)
    assert r.returncode == 0, (args, r.stdout, r.stderr)
    return r.stdout + r.stderr


def _tables(con):
    return {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def _indexes(con):
    return {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='index' AND tbl_name='notifications'")}


def test_0023_creates_notifications_and_round_trips():
    subprocess.run([sys.executable, "-c",
                    "from app.database import Base, engine; import app.models; Base.metadata.create_all(bind=engine)"],
                   cwd=BACKEND, env=ENV, check=True)
    con = sqlite3.connect(DB)
    assert "notifications" in _tables(con)  # the models declare it
    con.execute("DROP TABLE notifications")  # pre-0023 shape
    con.execute("INSERT INTO institutes (id,name,owner_phone,hashed_password,phone_verified) VALUES ('i1','I','801','x',0)")
    con.commit()
    con.close()

    _alembic("stamp", "0022")
    _alembic("upgrade", "head")
    con = sqlite3.connect(DB)
    assert "notifications" in _tables(con) and "ix_notifications_recipient" in _indexes(con)
    cols = {r[1]: r[3] for r in con.execute("PRAGMA table_info(notifications)")}  # name -> notnull
    assert set(cols) == {"id", "recipient_role", "recipient_id", "kind", "title", "body", "link", "created_at", "read_at"}
    assert cols["recipient_role"] and cols["recipient_id"] and cols["kind"] and cols["title"] and cols["created_at"]
    assert not cols["read_at"] and not cols["body"] and not cols["link"]
    assert con.execute("SELECT count(*) FROM institutes").fetchone()[0] == 1       # untouched
    assert con.execute("SELECT version_num FROM alembic_version").fetchone()[0] == "0025"  # head moved on (0025 = auth_lockouts)
    con.close()

    _alembic("downgrade", "0022")
    con = sqlite3.connect(DB)
    assert "notifications" not in _tables(con) and con.execute("SELECT count(*) FROM institutes").fetchone()[0] == 1
    con.close()
    _alembic("upgrade", "head")
    con = sqlite3.connect(DB)
    assert "notifications" in _tables(con)
    con.close()
