"""Migration 0025: the auth_lockouts table (per-phone wrong-guess counter). One new table, nothing
existing touched; downgrade drops it and a re-upgrade brings it back.

Run from backend/:   python -m pytest tests/test_migration_0025.py -q
SQLite only. The DB is built from the models, the 0025 table is removed (the pre-0025 shape), the DB is
stamped 0024 and upgraded.
"""
import os
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
DB = Path(tempfile.mkdtemp()) / "mig25.db"
ENV = {**os.environ, "DATABASE_URL": f"sqlite:///{DB}", "JWT_SECRET": "x"}


def _alembic(*args):
    r = subprocess.run([sys.executable, "-m", "alembic", *args], cwd=BACKEND, env=ENV, capture_output=True, text=True)
    assert r.returncode == 0, (args, r.stdout, r.stderr)
    return r.stdout + r.stderr


def _tables(con):
    return {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def test_0025_creates_auth_lockouts_and_round_trips():
    subprocess.run([sys.executable, "-c",
                    "from app.database import Base, engine; import app.models; Base.metadata.create_all(bind=engine)"],
                   cwd=BACKEND, env=ENV, check=True)
    con = sqlite3.connect(DB)
    assert "auth_lockouts" in _tables(con)  # the models declare it
    con.execute("DROP TABLE auth_lockouts")  # pre-0025 shape
    con.execute("INSERT INTO institutes (id,name,owner_phone,hashed_password,phone_verified) VALUES ('i1','I','801','x',0)")
    con.commit()
    con.close()

    _alembic("stamp", "0024")
    _alembic("upgrade", "head")
    con = sqlite3.connect(DB)
    assert con.execute("SELECT version_num FROM alembic_version").fetchone()[0] == "0025"
    cols = {r[1] for r in con.execute("PRAGMA table_info(auth_lockouts)")}
    assert cols == {"id", "scope", "key", "failures", "window_started_at", "locked_until", "lock_count", "updated_at"}
    assert con.execute("SELECT COUNT(*) FROM institutes").fetchone()[0] == 1  # existing data untouched
    # one row per (scope, key)
    con.execute("INSERT INTO auth_lockouts (id,scope,key,failures,window_started_at,lock_count,updated_at) "
                "VALUES ('a','parent_pin','900',1,'2026-01-01',0,'2026-01-01')")
    try:
        con.execute("INSERT INTO auth_lockouts (id,scope,key,failures,window_started_at,lock_count,updated_at) "
                    "VALUES ('b','parent_pin','900',1,'2026-01-01',0,'2026-01-01')")
        raise AssertionError("duplicate (scope, key) was accepted")
    except sqlite3.IntegrityError:
        pass
    con.close()

    _alembic("downgrade", "0024")
    con = sqlite3.connect(DB)
    assert "auth_lockouts" not in _tables(con)
    assert con.execute("SELECT COUNT(*) FROM institutes").fetchone()[0] == 1
    con.close()
    _alembic("upgrade", "head")
    con = sqlite3.connect(DB)
    assert "auth_lockouts" in _tables(con)
    con.close()
