"""Gap audit B3 + B4 (read-only views): students see announcements, parents see the class schedule.

Run from backend/:   python -m pytest tests/test_student_parent_views.py -q
"""
from datetime import timedelta

from tests.test_billing_flow import (  # noqa: F401  (import sets env + creates schema)
    client, mk_teacher, mk_institute, mk_student, SessionLocal,
)
from app.auth import create_access_token
from app.models import Announcement, Batch, ClassSession, ClassStatus
from app.timeutil import utcnow


def _mk(model, **kw):
    db = SessionLocal()
    row = model(**kw)
    db.add(row)
    db.commit()
    rid = row.id
    db.close()
    return rid


def _parent(sid):
    return {"Authorization": f"Bearer {create_access_token(sid, 'parent')}"}


def _ann(title, **kw):
    return _mk(Announcement, title=title, body="body", **kw)


def _cls(iid, bid, status=ClassStatus.scheduled, subject="Maths", hours=24):
    start = utcnow() + timedelta(hours=hours)
    return _mk(ClassSession, institute_id=iid, batch_id=bid, subject=subject, status=status,
               start_time=start, end_time=start + timedelta(hours=1))


def _world():
    iid, ih = mk_institute(trial=True)
    a, b = (_mk(Batch, institute_id=iid, name=n) for n in ("A", "B"))
    sa, ha = mk_student(institute_id=iid, batch_id=a)
    sb, hb = mk_student(institute_id=iid, batch_id=b)
    s0, h0 = mk_student(institute_id=iid)  # no batch
    return dict(iid=iid, a=a, b=b, sa=sa, ha=ha, sb=sb, hb=hb, s0=s0, h0=h0)


# ------------------------------- announcements for students -------------------------------
def test_student_sees_institute_wide_and_own_batch_notices_only():
    w = _world()
    other_iid, _ = mk_institute(trial=True)
    other_batch = _mk(Batch, institute_id=other_iid, name="X")
    _ann("everyone", institute_id=w["iid"])
    _ann("batch A only", institute_id=w["iid"], batch_id=w["a"])
    _ann("batch B only", institute_id=w["iid"], batch_id=w["b"])
    _ann("other institute", institute_id=other_iid)
    _ann("other institute batch", institute_id=other_iid, batch_id=other_batch)
    titles = lambda h: sorted(x["title"] for x in client.get("/students/me/announcements", headers=h).json())
    assert titles(w["ha"]) == ["batch A only", "everyone"]
    assert titles(w["hb"]) == ["batch B only", "everyone"]
    assert titles(w["h0"]) == ["everyone"]  # no batch: institute-wide notices only


def test_student_and_parent_see_the_same_notices():
    w = _world()
    _ann("everyone", institute_id=w["iid"])
    _ann("batch A only", institute_id=w["iid"], batch_id=w["a"])
    s = client.get("/students/me/announcements", headers=w["ha"]).json()
    p = client.get("/parents/announcements", headers=_parent(w["sa"])).json()
    assert [x["id"] for x in s] == [x["id"] for x in p] and len(s) == 2


def test_freelancer_student_only_sees_their_own_teachers_notices():
    tid, _ = mk_teacher(trial=True)
    other, _ = mk_teacher(trial=True)
    sid, sh = mk_student(teacher_id=tid)
    _ann("mine", teacher_id=tid)
    _ann("someone else's", teacher_id=other)
    assert [x["title"] for x in client.get("/students/me/announcements", headers=sh).json()] == ["mine"]


def test_student_announcements_need_a_student_login():
    w = _world()
    _, th = mk_teacher(institute_id=w["iid"])
    assert client.get("/students/me/announcements").status_code == 401
    assert client.get("/students/me/announcements", headers=th).status_code in (401, 403)
    assert client.get("/students/me/announcements", headers=_parent(w["sa"])).status_code in (401, 403)


# ------------------------------- class schedule for parents -------------------------------
def test_parent_sees_childs_batch_classes_including_cancelled():
    w = _world()
    other_iid, _ = mk_institute(trial=True)
    other_batch = _mk(Batch, institute_id=other_iid, name="X")
    ok = _cls(w["iid"], w["a"], subject="Maths")
    gone = _cls(w["iid"], w["a"], status=ClassStatus.cancelled, subject="Physics", hours=48)
    _cls(w["iid"], w["b"], subject="Other batch")
    _cls(other_iid, other_batch, subject="Other institute")
    rows = client.get("/parents/classes", headers=_parent(w["sa"])).json()
    assert {r["id"] for r in rows} == {ok, gone}
    assert {r["status"] for r in rows} == {"scheduled", "cancelled"}
    # the parent sees exactly what the student sees
    mine = client.get("/classes/my", headers=w["ha"]).json()
    assert [r["id"] for r in rows] == [r["id"] for r in mine]


def test_parent_of_batchless_student_sees_no_classes_and_roles_are_enforced():
    w = _world()
    _cls(w["iid"], w["a"])
    assert client.get("/parents/classes", headers=_parent(w["s0"])).json() == []
    _, th = mk_teacher(institute_id=w["iid"])
    assert client.get("/parents/classes").status_code == 401
    assert client.get("/parents/classes", headers=th).status_code in (401, 403)
    assert client.get("/parents/classes", headers=w["ha"]).status_code in (401, 403)  # a student token is not a parent
