"""Gap audit B4: in-app notification centre. Every event that used to reach people only by
WhatsApp/SMS now also leaves a row in `notifications`, readable by the recipient's own login.

Run from backend/:   python -m pytest tests/test_inapp_notifications.py -q
"""
from datetime import timedelta

import pytest

from tests.test_billing_flow import (  # noqa: F401  (import sets env + creates schema)
    client, mk_teacher, mk_institute, mk_student, _parent_h, SessionLocal,
)
from app.auth import create_access_token, hash_password
from app.models import (
    Batch, ClassSession, ClassStatus, Notification, ParentRequest, Student, TeacherBatchAssignment,
)
from app.services import events
from app.routers import attendance as attendance_router, classes as classes_router, tests as tests_router
from app.timeutil import utcnow


@pytest.fixture(autouse=True)
def sent(monkeypatch):
    """No real WhatsApp/SMS. Default result is 'failed' on purpose: the in-app row must not
    depend on the external channel working."""
    log = []
    fake = lambda phone, msg, template=None, params=None: (log.append((phone, msg)) or "failed")  # noqa: E731
    for mod in (events, classes_router, attendance_router, tests_router):
        monkeypatch.setattr(mod, "notify", fake)
    return log


def _mk(model, **kw):
    db = SessionLocal()
    row = model(**kw)
    db.add(row)
    db.commit()
    rid = row.id
    db.close()
    return rid


def _set_student(sid, **kw):
    db = SessionLocal()
    s = db.get(Student, sid)
    for k, v in kw.items():
        setattr(s, k, v)
    db.commit()
    db.close()


def _with_parent_login(sid):
    _set_student(sid, parent_pin_hash=hash_password("4321"), parent_phone="+919000000000")


def _rows(role, rid, kind=None):
    db = SessionLocal()
    q = db.query(Notification).filter(Notification.recipient_role == role, Notification.recipient_id == rid)
    if kind:
        q = q.filter(Notification.kind == kind)
    out = q.order_by(Notification.created_at).all()
    db.expunge_all()
    db.close()
    return out


def _h(role, rid):
    return {"Authorization": f"Bearer {create_access_token(rid, role)}"}


def _world():
    """Institute with batches A (teacher ta, students sa [+parent login], sa2 [no parent login]) and B (sb)."""
    iid, ih = mk_institute(trial=True)
    a = _mk(Batch, institute_id=iid, name="A")
    b = _mk(Batch, institute_id=iid, name="B")
    ta, tha = mk_teacher(institute_id=iid)
    tb, thb = mk_teacher(institute_id=iid)  # assigned to B only
    _mk(TeacherBatchAssignment, teacher_id=ta, batch_id=a)
    _mk(TeacherBatchAssignment, teacher_id=tb, batch_id=b)
    sa, sah = mk_student(institute_id=iid, batch_id=a)
    sa2, _ = mk_student(institute_id=iid, batch_id=a)
    sb, _ = mk_student(institute_id=iid, batch_id=b)
    _with_parent_login(sa)
    _with_parent_login(sb)
    return dict(iid=iid, ih=ih, a=a, b=b, ta=ta, tha=tha, tb=tb, thb=thb, sa=sa, sah=sah, sa2=sa2, sb=sb)


def _class(iid, bid, tid, hours_from_now=24, status=ClassStatus.scheduled):
    start = utcnow() + timedelta(hours=hours_from_now)
    return _mk(ClassSession, institute_id=iid, batch_id=bid, teacher_id=tid, subject="Maths",
               status=status, start_time=start, end_time=start + timedelta(hours=1))


# ======================= events create rows =======================
def test_cancel_notifies_students_parents_and_admin_even_when_whatsapp_fails():
    w = _world()
    cid = _class(w["iid"], w["a"], w["ta"])
    r = client.post(f"/classes/{cid}/cancel", headers=w["tha"], json={"reason": "Sick"})
    assert r.status_code == 200, r.text

    for sid in (w["sa"], w["sa2"]):                                  # both students in batch A
        rows = _rows("student", sid, "class_cancelled")
        assert len(rows) == 1 and "Maths" in rows[0].title and "Sick" in (rows[0].body or "")
        assert rows[0].read_at is None
    assert len(_rows("parent", w["sa"], "class_cancelled")) == 1       # parent with a login
    assert _rows("parent", w["sa2"]) == []                             # no parent login -> nobody to read it
    assert _rows("student", w["sb"]) == [] and _rows("parent", w["sb"]) == []   # other batch untouched
    admin = _rows("institute_admin", w["iid"], "class_cancelled_staff")
    assert len(admin) == 1 and "cancelled" in admin[0].title.lower()
    assert _rows("teacher", w["ta"]) == [] and _rows("teacher", w["tb"]) == []  # teachers are not spammed


def test_freelancer_cancel_has_no_admin_row_but_students_are_told():
    tid, th = mk_teacher()
    b = _mk(Batch, teacher_id=tid, name="Solo")
    sid, _ = mk_student(teacher_id=tid, batch_id=b)
    cid = _mk(ClassSession, teacher_id=tid, batch_id=b, subject="Physics", status=ClassStatus.scheduled,
              start_time=utcnow() + timedelta(days=1), end_time=utcnow() + timedelta(days=1, hours=1))
    assert client.post(f"/classes/{cid}/cancel", headers=th, json={}).status_code == 200
    assert len(_rows("student", sid, "class_cancelled")) == 1
    assert _rows("teacher", tid) == []                                   # the canceller is not told about their own action


def test_schedule_and_reschedule_create_rows_for_the_batch_only():
    w = _world()
    start = (utcnow() + timedelta(days=2)).isoformat()
    end = (utcnow() + timedelta(days=2, hours=1)).isoformat()
    r = client.post("/classes", headers=w["tha"], json={"batch_id": w["a"], "subject": "Chem", "start_time": start, "end_time": end})
    assert r.status_code == 200, r.text
    assert len(_rows("student", w["sa"], "class_scheduled")) == 1 and _rows("student", w["sb"]) == []

    cid = r.json()["id"]
    start2 = (utcnow() + timedelta(days=3)).isoformat()
    end2 = (utcnow() + timedelta(days=3, hours=1)).isoformat()
    assert client.post(f"/classes/{cid}/reschedule", headers=w["tha"], json={"start_time": start2, "end_time": end2, "reason": "Exam"}).status_code == 200
    rows = _rows("student", w["sa"], "class_rescheduled")
    assert len(rows) == 1 and "Exam" in (rows[0].body or "")
    assert len(_rows("parent", w["sa"], "class_rescheduled")) == 1


def test_absent_mark_notifies_only_that_students_parent():
    w = _world()
    cid = _class(w["iid"], w["a"], w["ta"], hours_from_now=-3)
    r = client.post("/attendance/mark", headers=w["tha"], json={"class_session_id": cid, "marks": [
        {"student_id": w["sa"], "present": False}, {"student_id": w["sa2"], "present": True}]})
    assert r.status_code == 200, r.text
    rows = _rows("parent", w["sa"], "attendance_absent")
    assert len(rows) == 1 and "absent" in rows[0].title.lower() and "Maths" in (rows[0].body or "")
    assert _rows("student", w["sa"]) == [] and _rows("parent", w["sa2"]) == []


def test_test_result_notifies_student_and_parent():
    w = _world()
    tests_router._notify_result(w["iid"], w["sa"], "Unit 1", 8, 10)
    s = _rows("student", w["sa"], "test_result")
    p = _rows("parent", w["sa"], "test_result")
    assert len(s) == 1 and len(p) == 1
    assert "Unit 1" in s[0].title and "8/10" in (s[0].body or "")
    assert _rows("student", w["sa2"]) == []


def test_teacher_announcement_reaches_the_batch_students_and_parents():
    w = _world()
    r = client.post("/announcements", headers=w["tha"], json={"title": "Holiday", "body": "Closed Friday", "batch_id": w["a"]})
    assert r.status_code == 200, r.text
    assert len(_rows("student", w["sa"], "announcement")) == 1 and len(_rows("parent", w["sa"], "announcement")) == 1
    assert len(_rows("student", w["sa2"], "announcement")) == 1
    assert _rows("student", w["sb"]) == [] and _rows("parent", w["sb"]) == []


def test_admin_announcement_reaches_students_parents_and_the_teachers_concerned():
    w = _world()
    r = client.post("/institute/announcements", headers=w["ih"], json={"title": "Fees day", "body": "Pay by 5th"})
    assert r.status_code == 200, r.text
    for sid in (w["sa"], w["sa2"], w["sb"]):                           # institute-wide: every student
        assert len(_rows("student", sid, "announcement")) == 1
    assert len(_rows("parent", w["sa"], "announcement")) == 1 and len(_rows("parent", w["sb"], "announcement")) == 1
    assert len(_rows("teacher", w["ta"], "announcement_staff")) == 1 and len(_rows("teacher", w["tb"], "announcement_staff")) == 1

    client.post("/institute/announcements", headers=w["ih"], json={"title": "Only B", "body": "x", "batch_id": w["b"]})
    assert len(_rows("teacher", w["tb"], "announcement_staff")) == 2 and len(_rows("teacher", w["ta"], "announcement_staff")) == 1


def test_parent_request_and_replies_create_rows_for_the_right_people():
    w = _world()
    r = client.post("/parents/requests", headers=_parent_h(w["sa"]), json={"kind": "message", "body": "Why was he marked absent?"})
    assert r.status_code == 200, r.text
    rid = r.json()["id"]
    assert len(_rows("teacher", w["ta"], "parent_request")) == 1                 # the batch's teacher
    assert _rows("teacher", w["tb"]) == []                                         # a teacher of another batch
    assert len(_rows("institute_admin", w["iid"], "parent_request")) == 1

    # teacher replies -> the parent only
    assert client.patch(f"/parent-requests/{rid}", headers=w["tha"], json={"reply": "He was late."}).status_code == 200
    assert len(_rows("parent", w["sa"], "parent_reply")) == 1
    assert _rows("teacher", w["ta"], "admin_reply_staff") == []

    # admin replies -> parent and the batch's teacher
    r2 = client.post("/parents/requests", headers=_parent_h(w["sa"]), json={"kind": "message", "body": "Second question"})
    rid2 = r2.json()["id"]
    assert client.patch(f"/institute/parent-requests/{rid2}", headers=w["ih"], json={"reply": "Noted."}).status_code == 200
    assert len(_rows("parent", w["sa"], "parent_reply")) == 2
    assert len(_rows("teacher", w["ta"], "admin_reply_staff")) == 1


def test_freelancer_gets_the_parent_request_row():
    tid, th = mk_teacher()
    sid, _ = mk_student(teacher_id=tid)
    _with_parent_login(sid)
    assert client.post("/parents/requests", headers=_parent_h(sid), json={"kind": "message", "body": "Hello"}).status_code == 200
    assert len(_rows("teacher", tid, "parent_request")) == 1


# ======================= the API =======================
def _seed_rows(role, rid, n, **kw):
    db = SessionLocal()
    now = utcnow()
    for i in range(n):
        db.add(Notification(recipient_role=role, recipient_id=rid, kind=kw.get("kind", "x"),
                            title=f"n{i}", body="b", link=kw.get("link"), created_at=now + timedelta(seconds=i)))
    db.commit()
    db.close()


def test_list_is_newest_first_with_unread_count_limit_and_unread_only():
    tid, th = mk_teacher()
    _seed_rows("teacher", tid, 5)
    r = client.get("/notifications", headers=th)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["unread_count"] == 5 and [i["title"] for i in body["items"]] == ["n4", "n3", "n2", "n1", "n0"]
    assert all(i["is_read"] is False for i in body["items"])
    assert len(client.get("/notifications?limit=2", headers=th).json()["items"]) == 2
    assert client.get("/notifications?limit=0", headers=th).status_code == 422
    assert client.get("/notifications?limit=101", headers=th).status_code == 422

    first = body["items"][0]["id"]
    r = client.post(f"/notifications/{first}/read", headers=th)
    assert r.status_code == 200 and r.json()["is_read"] is True
    assert client.get("/notifications/unread-count", headers=th).json() == {"unread_count": 4}
    unread = client.get("/notifications?unread_only=true", headers=th).json()
    assert unread["unread_count"] == 4 and first not in [i["id"] for i in unread["items"]]


def test_mark_read_is_idempotent_and_mark_all_read_clears_the_count():
    tid, th = mk_teacher()
    _seed_rows("teacher", tid, 3)
    nid = client.get("/notifications", headers=th).json()["items"][0]["id"]
    db = SessionLocal()
    assert db.get(Notification, nid).read_at is None
    db.close()
    client.post(f"/notifications/{nid}/read", headers=th)
    db = SessionLocal()
    first_read_at = db.get(Notification, nid).read_at
    db.close()
    client.post(f"/notifications/{nid}/read", headers=th)
    db = SessionLocal()
    assert db.get(Notification, nid).read_at == first_read_at          # not overwritten
    db.close()
    r = client.post("/notifications/read-all", headers=th)
    assert r.status_code == 200 and r.json()["unread_count"] == 0
    assert client.get("/notifications/unread-count", headers=th).json() == {"unread_count": 0}
    assert client.get("/notifications", headers=th).json()["items"][0]["is_read"] is True


def test_every_role_sees_only_its_own_notifications():
    w = _world()
    pid = w["sa"]                                                       # parent and student share the student's id
    _seed_rows("student", w["sa"], 2, kind="mine-student")
    _seed_rows("parent", pid, 1, kind="mine-parent")
    _seed_rows("teacher", w["ta"], 1, kind="mine-teacher")
    _seed_rows("institute_admin", w["iid"], 1, kind="mine-admin")
    _seed_rows("student", w["sb"], 4, kind="someone-else")

    def kinds(h):
        return {i["kind"] for i in client.get("/notifications", headers=h).json()["items"]}
    assert kinds(_h("student", w["sa"])) == {"mine-student"}
    assert kinds(_h("parent", pid)) == {"mine-parent"}                  # same id, different role = different inbox
    assert kinds(w["tha"]) == {"mine-teacher"}
    assert kinds(w["ih"]) == {"mine-admin"}
    assert client.get("/notifications/unread-count", headers=_h("student", w["sa"])).json()["unread_count"] == 2


def test_cannot_read_or_mark_someone_elses_notification():
    w = _world()
    _seed_rows("student", w["sb"], 1)
    other = _rows("student", w["sb"])[0].id
    mine_h = _h("student", w["sa"])
    assert client.post(f"/notifications/{other}/read", headers=mine_h).status_code == 404
    # a parent token for the SAME student id must not mark that student's own row either
    assert client.post(f"/notifications/{other}/read", headers=_h("parent", w["sb"])).status_code == 404
    client.post("/notifications/read-all", headers=mine_h)               # mine only
    assert _rows("student", w["sb"])[0].read_at is None
    assert client.post("/notifications/does-not-exist/read", headers=mine_h).status_code == 404


def test_notifications_need_a_login_and_reject_the_platform_admin_token():
    assert client.get("/notifications").status_code == 401
    assert client.get("/notifications/unread-count").status_code == 401
    assert client.post("/notifications/read-all").status_code == 401
    pa = {"Authorization": f"Bearer {create_access_token('someone', 'platform_admin')}"}
    assert client.get("/notifications", headers=pa).status_code in (401, 403)


def test_deleting_a_student_removes_their_notifications():
    tid, th = mk_teacher()
    sid, _ = mk_student(teacher_id=tid)
    _seed_rows("student", sid, 2)
    _seed_rows("parent", sid, 1)
    keep, _ = mk_student(teacher_id=tid)
    _seed_rows("student", keep, 1)
    assert client.delete(f"/students/{sid}", headers=th).status_code == 200
    assert _rows("student", sid) == [] and _rows("parent", sid) == []
    assert len(_rows("student", keep)) == 1
