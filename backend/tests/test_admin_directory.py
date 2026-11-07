"""Roles plan step 4: super-admin sees every institute (teachers + student count) and every
freelance teacher (student count), read-only. Counts come from SQL COUNT/GROUP BY.

Run from backend/:   python -m pytest tests/test_admin_directory.py -q
"""
from sqlalchemy import event

from tests.test_billing_flow import (  # noqa: F401  (import sets env + creates schema)
    client, mk_teacher, mk_institute, mk_student, SessionLocal,
)
from tests.test_admin import mk_admin
from app.database import engine
from app.models import Batch, Institute, Teacher, TeacherBatchAssignment


def _mk(model, **kw):
    db = SessionLocal()
    row = model(**kw)
    db.add(row)
    db.commit()
    rid = row.id
    db.close()
    return rid


def _by_id(rows):
    return {r["id"]: r for r in rows}


def _world():
    _, _, ah = mk_admin()
    i1, _ = mk_institute()
    i2, _ = mk_institute()
    b1 = _mk(Batch, institute_id=i1, name="Class 10")
    b2 = _mk(Batch, institute_id=i1, name="Class 12")
    t1, _ = mk_teacher(institute_id=i1)
    t2, _ = mk_teacher(institute_id=i1)
    t3, _ = mk_teacher(institute_id=i2)
    _mk(TeacherBatchAssignment, teacher_id=t1, batch_id=b1)
    _mk(TeacherBatchAssignment, teacher_id=t1, batch_id=b2)
    for _ in range(3):
        mk_student(institute_id=i1, batch_id=b1)
    mk_student(institute_id=i2)
    f1, _ = mk_teacher()                                  # freelancers
    f2, _ = mk_teacher()
    f3, _ = mk_teacher()                                  # no students
    for _ in range(2):
        mk_student(teacher_id=f1)
    mk_student(teacher_id=f2)
    return dict(ah=ah, i1=i1, i2=i2, t1=t1, t2=t2, t3=t3, f1=f1, f2=f2, f3=f3)


def test_both_endpoints_are_platform_admin_only():
    w = _world()
    _, th = mk_teacher()
    _, ih = mk_institute()
    for path in ("/admin/institutes", "/admin/freelance-teachers"):
        assert client.get(path).status_code == 401
        assert client.get(path, headers=th).status_code in (401, 403)
        assert client.get(path, headers=ih).status_code in (401, 403)
        assert client.get(path, headers=w["ah"]).status_code == 200


def test_institutes_list_teachers_batches_and_student_counts():
    w = _world()
    rows = _by_id(client.get("/admin/institutes", headers=w["ah"]).json())
    i1, i2 = rows[w["i1"]], rows[w["i2"]]
    assert i1["student_count"] == 3 and i1["teacher_count"] == 2
    assert i2["student_count"] == 1 and i2["teacher_count"] == 1
    teachers = _by_id(i1["teachers"])
    assert set(teachers) == {w["t1"], w["t2"]}            # never another institute's teacher
    assert sorted(teachers[w["t1"]]["batches"]) == ["Class 10", "Class 12"]
    assert teachers[w["t2"]]["batches"] == []
    assert {"name", "phone"} <= set(teachers[w["t1"]])
    assert "hashed_password" not in str(i1)               # read-only, no secrets


def test_freelancers_and_institutes_are_never_mixed():
    w = _world()
    free = _by_id(client.get("/admin/freelance-teachers", headers=w["ah"]).json())
    assert {w["f1"], w["f2"], w["f3"]} <= set(free)
    assert not ({w["t1"], w["t2"], w["t3"]} & set(free))   # institute teachers are not freelancers
    assert free[w["f1"]]["student_count"] == 2
    assert free[w["f2"]]["student_count"] == 1
    assert free[w["f3"]]["student_count"] == 0             # zero, not missing
    inst = _by_id(client.get("/admin/institutes", headers=w["ah"]).json())
    assert not ({w["f1"], w["f2"], w["f3"]} & set(inst))


def test_institute_teacher_students_do_not_count_as_a_freelancers():
    """A student with institute_id set and a stray teacher_id must count for the institute only."""
    w = _world()
    mk_student(teacher_id=w["f1"], institute_id=w["i2"])
    free = _by_id(client.get("/admin/freelance-teachers", headers=w["ah"]).json())
    assert free[w["f1"]]["student_count"] == 2
    inst = _by_id(client.get("/admin/institutes", headers=w["ah"]).json())
    assert inst[w["i2"]]["student_count"] == 2


def test_search_and_paging():
    w = _world()
    db = SessionLocal()
    db.get(Institute, w["i1"]).name = "Zebra Classes"
    db.get(Teacher, w["f1"]).name = "Quentin Freelance"
    db.commit()
    db.close()
    r = client.get("/admin/institutes?q=zebra", headers=w["ah"]).json()
    assert [x["id"] for x in r] == [w["i1"]]
    r = client.get("/admin/freelance-teachers?q=quentin", headers=w["ah"]).json()
    assert [x["id"] for x in r] == [w["f1"]]
    assert len(client.get("/admin/freelance-teachers?limit=1", headers=w["ah"]).json()) == 1
    assert client.get("/admin/institutes?limit=0", headers=w["ah"]).status_code == 422
    assert client.get("/admin/institutes?limit=9999", headers=w["ah"]).status_code == 422


def test_counts_use_sql_group_by_not_row_loading():
    """Query count must not grow with the number of students (no per-row or load-all pattern)."""
    w = _world()
    stmts = []

    def grab(conn, cur, statement, *a):
        stmts.append(statement)

    event.listen(engine, "before_cursor_execute", grab)
    try:
        client.get("/admin/institutes", headers=w["ah"])
        n_few = len(stmts)
        for _ in range(15):
            mk_student(institute_id=w["i1"])
        stmts.clear()
        client.get("/admin/institutes", headers=w["ah"])
        n_many = len(stmts)
        stmts.clear()
        client.get("/admin/freelance-teachers", headers=w["ah"])
        free_sql = " ".join(stmts).upper()
    finally:
        event.remove(engine, "before_cursor_execute", grab)
    assert n_many == n_few
    assert "COUNT(" in free_sql and "GROUP BY" in free_sql
