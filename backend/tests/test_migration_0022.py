"""Migration 0022 drops teachers.is_owner and keeps every teacher row (and their batch assignments).

Run from backend/:   python -m pytest tests/test_migration_0022.py -q
SQLite only. DB is built from the models, is_owner is added back (the pre-0022 shape), data is
inserted, the DB is stamped 0021 and upgraded; then downgrade/re-upgrade are checked.
"""
import os
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
DB = Path(tempfile.mkdtemp()) / "mig22.db"
ENV = {**os.environ, "DATABASE_URL": f"sqlite:///{DB}", "JWT_SECRET": "x"}


def _alembic(*args):
    r = subprocess.run([sys.executable, "-m", "alembic", *args], cwd=BACKEND, env=ENV, capture_output=True, text=True)
    assert r.returncode == 0, (args, r.stdout, r.stderr)
    return r.stdout + r.stderr


def _cols(con):
    return {r[1] for r in con.execute("PRAGMA table_info(teachers)")}


def test_0022_drops_is_owner_and_keeps_rows():
    subprocess.run([sys.executable, "-c",
                    "from app.database import Base, engine; import app.models; Base.metadata.create_all(bind=engine)"],
                   cwd=BACKEND, env=ENV, check=True)
    con = sqlite3.connect(DB)
    assert "is_owner" not in _cols(con)  # the models no longer declare it
    con.execute("ALTER TABLE teachers ADD COLUMN is_owner BOOLEAN DEFAULT 0")  # pre-0022 shape
    con.execute("INSERT INTO institutes (id,name,owner_phone,hashed_password,phone_verified) VALUES ('i1','I','801','x',0)")
    con.execute("INSERT INTO teachers (id,institute_id,name,phone,hashed_password,phone_verified,is_owner) VALUES ('t1','i1','Own','900','x',1,1)")
    con.execute("INSERT INTO teachers (id,institute_id,name,phone,hashed_password,phone_verified,is_owner) VALUES ('t2','i1','Reg','901','x',1,0)")
    con.execute("INSERT INTO batches (id,institute_id,name) VALUES ('b1','i1','A')")
    con.execute("INSERT INTO teacher_batch_assignments (id,teacher_id,batch_id) VALUES ('a1','t2','b1')")
    con.commit()
    con.close()

    _alembic("stamp", "0021")
    _alembic("upgrade", "head")
    con = sqlite3.connect(DB)
    assert "is_owner" not in _cols(con)
    assert con.execute("SELECT id,name,institute_id FROM teachers ORDER BY id").fetchall() == [("t1", "Own", "i1"), ("t2", "Reg", "i1")]
    assert con.execute("SELECT teacher_id,batch_id FROM teacher_batch_assignments").fetchall() == [("t2", "b1")]
    assert con.execute("SELECT version_num FROM alembic_version").fetchone()[0] == "0025"  # head moved on (0025 = auth_lockouts)
    con.close()
    assert "0025" in _alembic("heads")
    chk = subprocess.run([sys.executable, "-m", "alembic", "check"], cwd=BACKEND, env=ENV, capture_output=True, text=True)
    assert "is_owner" not in chk.stdout + chk.stderr  # (SQLite UUID-vs-NUMERIC noise from older tables is unrelated)

    _alembic("downgrade", "0021")
    con = sqlite3.connect(DB)
    assert "is_owner" in _cols(con) and con.execute("SELECT count(*) FROM teachers").fetchone()[0] == 2
    con.close()
    _alembic("upgrade", "head")
    con = sqlite3.connect(DB)
    assert "is_owner" not in _cols(con)
