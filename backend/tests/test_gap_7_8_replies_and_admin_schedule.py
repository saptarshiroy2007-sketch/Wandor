"""Audit items 7 and 8 (2026-11-07).

7. Messaging was one-way: a student could send "please contact me" and a teacher could write to a parent, but
   a teacher could not write to / answer a STUDENT. New: teacher -> one student (in-app only, never a phone
   message: same cost rule as the student's own inquiries), scoped exactly like teacher -> parent.
8. The institute admin can now SCHEDULE a class (the week grid is frontend only and reads GET /institute/classes).

Run from backend/:   python -m pytest tests/test_gap_7_8_replies_and_admin_schedule.py -q
"""
from datetime import timedelta

import pytest

from tests.test_billing_flow import (  # noqa: F401  (import sets env + creates schema)
    client, mk_teacher, mk_institute, mk_student, SessionLocal,
)
from app.models import (
    Batch, ClassSession, ClassStatus, DirectMessage, Institute, Notification, Student, TeacherBatchAssignment,
)
from app.routers import classes as classes_router
from app.services import events
from app.timeutil import utcnow


@pytest.fixture(autouse=True)
def sent(monkeypatch):
    log = []
    fake = lambda phone, msg, template=None, params=None: (log.append((phone, template, msg)) or "whatsapp")  # noqa: E731
    for mod in (events, classes_router):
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


def _notes(role, rid, kind=None):
    db = SessionLocal()
    q = db.query(Notification).filter(Notification.recipient_role == role, Notification.recipient_id == rid)
    if kind:
        q = q.filter(Notification.kind == kind)
    out = q.all()
    db.close()
    return out


def _world():
    """Institute (phone alerts ON, to prove nothing goes to phones) with batch A (teacher ta, students s1, s2)
    and batch B (teacher tb, student s3)."""
    iid, ih = mk_institute(trial=True)
    db = SessionLocal()
    db.get(Institute, iid).phone_alerts_enabled = True
    db.commit()
    db.close()
    a, b = _mk(Batch, institute_id=iid, name="A"), _mk(Batch, institute_id=iid, name="B")
    ta, tha = mk_teacher(institute_id=iid)
    tb, thb = mk_teacher(institute_id=iid)
    _mk(TeacherBatchAssignment, teacher_id=ta, batch_id=a)
    _mk(TeacherBatchAssignment, teacher_id=tb, batch_id=b)
    s1, s1h = mk_student(institute_id=iid, batch_id=a)
    s2, s2h = mk_student(institute_id=iid, batch_id=a)
    s3, s3h = mk_student(institute_id=iid, batch_id=b)
    return dict(iid=iid, ih=ih, a=a, b=b, ta=ta, tha=tha, tb=tb, thb=thb, s1=s1, s1h=s1h, s2=s2, s2h=s2h, s3=s3, s3h=s3h)


# ============================ 7. teacher -> student ============================
def test_teacher_messages_a_student_in_app_only_never_a_phone(sent):
    w = _world()
    r = client.post("/student-messages", headers=w["tha"], json={"student_id": w["s1"], "body": "Bring your notebook"})
    assert r.status_code == 200, r.text
    assert r.json()["body"] == "Bring your notebook" and r.json()["from_name"]
    assert _notes("student", w["s1"], "teacher_message_student")
    assert not _notes("student", w["s2"])          # only that student
    assert not _notes("parent", w["s1"])           # the parent is not copied
    assert not sent                                # never a phone message, even with the switch ON


def test_student_sees_messages_from_teachers_and_only_their_own():
    w = _world()
    client.post("/student-messages", headers=w["tha"], json={"student_id": w["s1"], "body": "for s1"})
    client.post("/student-messages", headers=w["tha"], json={"student_id": w["s2"], "body": "for s2"})
    mine = client.get("/students/me/messages", headers=w["s1h"]).json()
    assert [m["body"] for m in mine] == ["for s1"] and mine[0]["from_name"]
    assert [m["body"] for m in client.get("/students/me/messages", headers=w["s2h"]).json()] == ["for s2"]


def test_a_students_own_inquiries_and_parent_messages_do_not_show_up_as_messages_from_teachers():
    w = _world()
    client.post("/students/me/inquiries", headers=w["s1h"], json={"body": "inquiry"})
    client.post("/parent-messages", headers=w["tha"], json={"student_id": w["s1"], "body": "to parent"})
    client.post("/student-messages", headers=w["tha"], json={"student_id": w["s1"], "body": "to student"})
    assert [m["body"] for m in client.get("/students/me/messages", headers=w["s1h"]).json()] == ["to student"]
    assert [m["body"] for m in client.get("/students/me/inquiries", headers=w["s1h"]).json()] == ["inquiry"]
    assert [m["body"] for m in client.get("/parents/messages", headers=_parent_headers(w["s1"])).json()] == ["to parent"]


def _parent_headers(student_id):
    from tests.test_billing_flow import _parent_h
    return _parent_h(student_id)


def test_teacher_cannot_message_a_student_outside_their_scope():
    w = _world()
    assert client.post("/student-messages", headers=w["tha"], json={"student_id": w["s3"], "body": "x"}).status_code == 404
    assert client.post("/student-messages", headers=w["tha"], json={"student_id": "nope", "body": "x"}).status_code == 404
    t2, t2h = mk_teacher()   # freelancer
    assert client.post("/student-messages", headers=t2h, json={"student_id": w["s1"], "body": "x"}).status_code == 404
    assert not _notes("student", w["s3"]) and not _notes("student", w["s1"])


def test_freelancer_messages_their_own_student():
    tid, th = mk_teacher()
    sid, sh = mk_student(teacher_id=tid)
    assert client.post("/student-messages", headers=th, json={"student_id": sid, "body": "hello"}).status_code == 200
    assert [m["body"] for m in client.get("/students/me/messages", headers=sh).json()] == ["hello"]


def test_teacher_lists_what_they_sent_to_students_scoped():
    w = _world()
    client.post("/student-messages", headers=w["tha"], json={"student_id": w["s1"], "body": "one"})
    client.post("/student-messages", headers=w["thb"], json={"student_id": w["s3"], "body": "two"})
    a = client.get("/student-messages", headers=w["tha"]).json()
    assert [m["body"] for m in a] == ["one"] and a[0]["student_name"]
    assert [m["body"] for m in client.get("/student-messages", headers=w["thb"]).json()] == ["two"]
    only = client.get(f"/student-messages?student_id={w['s1']}", headers=w["tha"]).json()
    assert [m["body"] for m in only] == ["one"]


def test_teacher_to_student_validation_auth_and_token_roles():
    w = _world()
    for bad in ("", "   ", "x" * 1501):
        assert client.post("/student-messages", headers=w["tha"], json={"student_id": w["s1"], "body": bad}).status_code == 422
    assert client.post("/student-messages", json={"student_id": w["s1"], "body": "x"}).status_code in (401, 403)
    # a student token cannot send, a teacher token cannot read the student's inbox
    assert client.post("/student-messages", headers=w["s1h"], json={"student_id": w["s1"], "body": "x"}).status_code in (401, 403)
    assert client.get("/students/me/messages", headers=w["tha"]).status_code in (401, 403)
    assert client.get("/student-messages", headers=w["s1h"]).status_code in (401, 403)


def test_deleting_a_student_removes_messages_to_them():
    w = _world()
    client.post("/student-messages", headers=w["tha"], json={"student_id": w["s1"], "body": "bye"})
    from app.services.cleanup import delete_student
    db = SessionLocal()
    delete_student(db, db.get(Student, w["s1"]))
    db.commit()
    assert db.query(DirectMessage).filter(DirectMessage.student_id == w["s1"]).count() == 0
    db.close()


# ============================ 8. admin schedules a class ============================
def _times(hours_ahead=24, length=1):
    s = utcnow() + timedelta(hours=hours_ahead)
    return s.isoformat() + "Z", (s + timedelta(hours=length)).isoformat() + "Z"


def _body(w, **over):
    s, e = _times()
    b = {"batch_id": w["a"], "subject": "Physics", "start_time": s, "end_time": e, "teacher_id": w["ta"]}
    b.update(over)
    return b


def test_admin_schedules_a_class_and_it_shows_in_the_timetable(sent):
    w = _world()
    r = client.post("/institute/classes", headers=w["ih"], json=_body(w))
    assert r.status_code == 200, r.text
    row = r.json()
    assert row["subject"] == "Physics" and row["batch_name"] == "A" and row["teacher_id"] == w["ta"]
    assert row["status"] == "scheduled" and row["student_count"] == 2
    rows = client.get("/institute/classes", headers=w["ih"]).json()
    assert [c["id"] for c in rows] == [row["id"]]
    # the teacher's own list shows it too (it is a real class session of the institute)
    assert [c["id"] for c in client.get("/classes", headers=w["tha"]).json()] == [row["id"]]


def test_admin_scheduled_class_tells_the_batch_and_the_teacher_but_not_other_batches(sent):
    w = _world()
    client.post("/institute/classes", headers=w["ih"], json=_body(w))
    assert _notes("student", w["s1"], "class_scheduled") and _notes("student", w["s2"], "class_scheduled")
    assert not _notes("student", w["s3"])
    assert _notes("teacher", w["ta"], "class_changed_by_admin")
    assert not _notes("teacher", w["tb"])
    phones = {p for p, _t, _m in sent}
    assert phones  # batch students are told by phone, exactly like a teacher-scheduled class


def test_admin_can_schedule_without_a_teacher():
    w = _world()
    r = client.post("/institute/classes", headers=w["ih"], json=_body(w, teacher_id=None))
    assert r.status_code == 200, r.text
    assert r.json()["teacher_id"] is None
    assert _notes("teacher", w["ta"], "class_changed_by_admin")   # the batch's teacher still hears of it


def test_admin_cannot_use_another_institutes_batch_or_teacher():
    w = _world()
    other = _world()
    assert client.post("/institute/classes", headers=w["ih"], json=_body(w, batch_id=other["a"])).status_code == 404
    assert client.post("/institute/classes", headers=w["ih"], json=_body(w, teacher_id=other["ta"])).status_code == 400
    assert client.post("/institute/classes", headers=w["ih"], json=_body(w, batch_id="nope")).status_code == 404
    db = SessionLocal()
    assert db.query(ClassSession).filter(ClassSession.institute_id.in_([w["iid"], other["iid"]])).count() == 0
    db.close()


def test_admin_cannot_pick_a_teacher_who_is_not_assigned_to_that_batch():
    w = _world()
    r = client.post("/institute/classes", headers=w["ih"], json=_body(w, teacher_id=w["tb"]))  # tb teaches batch B
    assert r.status_code == 400 and "assigned" in r.json()["detail"].lower()


def test_admin_schedule_validation_and_auth():
    w = _world()
    s, e = _times()
    assert client.post("/institute/classes", headers=w["ih"], json=_body(w, start_time=e, end_time=s)).status_code == 422
    assert client.post("/institute/classes", headers=w["ih"], json=_body(w, subject="  ")).status_code == 422
    assert client.post("/institute/classes", json=_body(w)).status_code in (401, 403)
    assert client.post("/institute/classes", headers=w["tha"], json=_body(w)).status_code in (401, 403)  # a teacher is not the admin


def test_admin_scheduled_class_can_then_be_moved_and_cancelled_with_the_existing_routes():
    w = _world()
    cid = client.post("/institute/classes", headers=w["ih"], json=_body(w)).json()["id"]
    s, e = _times(48)
    assert client.post(f"/institute/classes/{cid}/reschedule", headers=w["ih"], json={"start_time": s, "end_time": e}).status_code == 200
    assert client.post(f"/institute/classes/{cid}/cancel", headers=w["ih"], json={"reason": "holiday"}).status_code == 200
    db = SessionLocal()
    assert db.get(ClassSession, cid).status == ClassStatus.cancelled
    db.close()
