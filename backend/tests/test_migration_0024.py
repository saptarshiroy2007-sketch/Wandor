"""Migration 0024 (B6 messaging): institutes/teachers.phone_alerts_enabled (default false),
announcements.priority (default 'normal') and the direct_messages table. Existing rows are untouched
and get the safe defaults (alerts OFF, priority normal).

Run from backend/:   python -m pytest tests/test_migration_0024.py -q
SQLite only. DB is built from the models, the 0024 objects are removed (the pre-0024 shape), the DB is
stamped 0023 and upgraded; then downgrade / re-upgrade are checked.
"""
import os
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
DB = Path(tempfile.mkdtemp()) / "mig24.db"
ENV = {**os.environ, "DATABASE_URL": f"sqlite:///{DB}", "JWT_SECRET": "x"}


def _alembic(*args):
    r = subprocess.run([sys.executable, "-m", "alembic", *args], cwd=BACKEND, env=ENV, capture_output=True, text=True)
    assert r.returncode == 0, (args, r.stdout, r.stderr)
    return r.stdout + r.stderr


def _tables(con):
    return {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def _cols(con, table):
    return {r[1]: r for r in con.execute(f"PRAGMA table_info({table})")}


def test_0024_adds_alert_switches_priority_and_direct_messages_and_round_trips():
    subprocess.run([sys.executable, "-c",
                    "from app.database import Base, engine; import app.models; Base.metadata.create_all(bind=engine)"],
                   cwd=BACKEND, env=ENV, check=True)
    con = sqlite3.connect(DB)
    assert "direct_messages" in _tables(con)  # the models declare it
    con.execute("DROP TABLE direct_messages")  # pre-0024 shape
    for table, col in (("institutes", "phone_alerts_enabled"), ("teachers", "phone_alerts_enabled"),
                       ("announcements", "priority")):
        con.execute(f"ALTER TABLE {table} DROP COLUMN {col}")
    con.execute("INSERT INTO institutes (id,name,owner_phone,hashed_password,phone_verified) VALUES ('i1','I','801','x',0)")
    con.execute("INSERT INTO announcements (id,institute_id,title,body,created_at) VALUES ('a1','i1','t','b','2026-01-01')")
    con.commit()
    con.close()

    _alembic("stamp", "0023")
    _alembic("upgrade", "head")
    con = sqlite3.connect(DB)
    assert con.execute("SELECT version_num FROM alembic_version").fetchone()[0] == "0025"  # head moved on (0025 = auth_lockouts)
    assert "direct_messages" in _tables(con)
    assert set(_cols(con, "direct_messages")) == {
        "id", "institute_id", "teacher_id", "student_id", "direction", "sender_teacher_id", "body", "created_at"}
    assert "phone_alerts_enabled" in _cols(con, "institutes") and "phone_alerts_enabled" in _cols(con, "teachers")
    assert "priority" in _cols(con, "announcements")
    # existing rows are kept and get the SAFE defaults: alerts off, priority normal
    assert con.execute("SELECT phone_alerts_enabled FROM institutes WHERE id='i1'").fetchone()[0] in (0, False)
    assert con.execute("SELECT priority FROM announcements WHERE id='a1'").fetchone()[0] == "normal"
    con.close()

    _alembic("downgrade", "0023")
    con = sqlite3.connect(DB)
    assert "direct_messages" not in _tables(con)
    assert "phone_alerts_enabled" not in _cols(con, "institutes") and "priority" not in _cols(con, "announcements")
    assert con.execute("SELECT count(*) FROM institutes").fetchone()[0] == 1
    assert con.execute("SELECT count(*) FROM announcements").fetchone()[0] == 1
    con.close()
    _alembic("upgrade", "head")
    con = sqlite3.connect(DB)
    assert "direct_messages" in _tables(con)
    con.close()
