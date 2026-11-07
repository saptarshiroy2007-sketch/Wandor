"""Owner's notification rules (2026-11-03):
 1. teacher cancels a class -> students + parents, plus the institute admin if the teacher belongs to an institute
 2. parent sends a message / PTM request -> the teacher(s) and the institute admin
 3. teacher or admin replies -> the parent
 4. admin replies or posts an announcement -> the teachers concerned
Run from backend/:   python -m pytest tests/test_notifications_roles.py -q
"""
from datetime import timedelta

import pytest

from tests.test_billing_flow import (  # noqa: F401  (import sets env + creates schema)
    client, mk_teacher, mk_institute, mk_student, _parent_h, SessionLocal,
)
from app.models import (
    Batch, ClassSession, ClassStatus, Institute, NotificationLog, ParentRequest, Student, Teacher,
    TeacherBatchAssignment,
)
from app.services import events
from app.routers import classes as classes_router
from app.timeutil import utcnow


@pytest.fixture(autouse=True)
def sent(monkeypatch):
    log = []
    fake = lambda phone, msg, template=None, params=None: (log.append((phone, msg)) or "whatsapp")  # noqa: E731
    monkeypatch.setattr(events, "notify", fake)
    monkeypatch.setattr(classes_router, "notify", fake)
    return log


def _mk(model, **kw):
    db = SessionLocal()
    row = model(**kw)
    db.add(row)
    db.commit()
    rid = row.id
    db.close()
    return rid


def _phone_of(model, id_):
    db = SessionLocal()
    v = db.get(model, id_)
    p = getattr(v, "owner_phone", None) or v.phone
    db.close()
    return p


def _set(model, id_, **kw):
    db = SessionLocal()
    row = db.get(model, id_)
    for k, v in kw.items():
        setattr(row, k, v)
    db.commit()
    db.close()


def _world():
    iid, ih = mk_institute(trial=True)
    a = _mk(Batch, institute_id=iid, name="A")
    b = _mk(Batch, institute_id=iid, name="B")          # B has no teacher
    ta, tha = mk_teacher(institute_id=iid)
    tb, thb = mk_teacher(institute_id=iid)               # teaches nothing in A
    _mk(TeacherBatchAssignment, teacher_id=ta, batch_id=a)
    sa, _ = mk_student(institute_id=iid, batch_id=a)
    sb, _ = mk_student(institute_id=iid, batch_id=b)
    _set(Student, sa, parent_phone="+9100000A01")
    _set(Student, sb, parent_phone="+9100000B01")
    return dict(iid=iid, ih=ih, a=a, b=b, ta=ta, tha=tha, tb=tb, thb=thb, sa=sa, sb=sb)


def _class(iid, bid, tid):
    start = utcnow() + timedelta(days=1)
    return _mk(ClassSession, institute_id=iid, batch_id=bid, teacher_id=tid, subject="Maths",
               status=ClassStatus.scheduled, start_time=start, end_time=start + timedelta(hours=1))


def _phones(sent):
    return [p for p, _ in sent]


# ------------------------------- 1. class cancellation -------------------------------
def test_institute_teacher_cancel_notifies_students_parents_and_the_institute(sent):
    w = _world()
    cid = _class(w["iid"], w["a"], w["ta"])
    r = client.post(f"/classes/{cid}/cancel", headers=w["tha"], json={"reason": "Sick"})
    assert r.status_code == 200, r.text
    phones = _phones(sent)
    assert _phone_of(Student, w["sa"]) in phones and "+9100000A01" in phones          # student + parent
    assert _phone_of(Institute, w["iid"]) in phones                                    # institute admin
    assert _phone_of(Student, w["sb"]) not in phones and "+9100000B01" not in phones   # other batch untouched
    msg = next(m for p, m in sent if p == _phone_of(Institute, w["iid"]))
    assert "Maths" in msg and "A" in msg and "Sick" in msg
    assert _phone_of(Teacher, w["ta"]) not in phones                                   # the canceller is not spammed
    assert _phone_of(Teacher, w["tb"]) not in phones


def test_freelancer_cancel_notifies_only_students_and_parents(sent):
    tid, th = mk_teacher()
    bid = _mk(Batch, teacher_id=tid, name="F")
    sid, _ = mk_student(teacher_id=tid, batch_id=bid)
    _set(Student, sid, parent_phone="+9100000F01")
    cid = _mk(ClassSession, teacher_id=tid, batch_id=bid, subject="Chem", status=ClassStatus.scheduled,
              start_time=utcnow() + timedelta(days=1), end_time=utcnow() + timedelta(days=1, hours=1))
    assert client.post(f"/classes/{cid}/cancel", headers=th, json={"reason": ""}).status_code == 200
    assert sorted(_phones(sent)) == sorted([_phone_of(Student, sid), "+9100000F01"])


def test_cancelling_twice_does_not_notify_again(sent):
    w = _world()
    cid = _class(w["iid"], w["a"], w["ta"])
    client.post(f"/classes/{cid}/cancel", headers=w["tha"], json={})
    n = len(sent)
    assert client.post(f"/classes/{cid}/cancel", headers=w["tha"], json={}).status_code == 400
    assert len(sent) == n


def test_teacher_cannot_cancel_another_batchs_class(sent):
    w = _world()
    cid = _class(w["iid"], w["b"], w["tb"])
    assert client.post(f"/classes/{cid}/cancel", headers=w["tha"], json={}).status_code == 404
    assert sent == []


# ------------------------------- 2. parent sends -> teacher + admin -------------------------------
def test_parent_request_notifies_batch_teachers_and_admin_only(sent):
    w = _world()
    r = client.post("/parents/requests", headers=_parent_h(w["sa"]), json={"kind": "message", "body": "Hello sir"})
    assert r.status_code == 200, r.text
    phones = _phones(sent)
    assert sorted(phones) == sorted([_phone_of(Teacher, w["ta"]), _phone_of(Institute, w["iid"])])
    assert _phone_of(Teacher, w["tb"]) not in phones          # teaches no batch of this student
    assert all("Hello sir" in m or "message" in m.lower() for _, m in sent)


def test_parent_request_for_unstaffed_batch_still_reaches_the_admin(sent):
    w = _world()
    client.post("/parents/requests", headers=_parent_h(w["sb"]), json={"kind": "ptm", "body": "Meet?", "preferred_time": "Sat 5pm"})
    assert _phones(sent) == [_phone_of(Institute, w["iid"])]


def test_freelancer_parent_request_notifies_the_teacher_only(sent):
    tid, th = mk_teacher()
    sid, _ = mk_student(teacher_id=tid)
    client.post("/parents/requests", headers=_parent_h(sid), json={"kind": "message", "body": "Hi"})
    assert _phones(sent) == [_phone_of(Teacher, tid)]


# ------------------------------- 3 + 4. replies -------------------------------
def _req(w, sid="sa"):
    return _mk(ParentRequest, institute_id=w["iid"], student_id=w[sid], kind="message", body="q", status="new")


def test_teacher_reply_notifies_the_parent_only(sent):
    w = _world()
    rid = _req(w)
    r = client.patch(f"/parent-requests/{rid}", headers=w["tha"], json={"reply": "Yes, on Friday"})
    assert r.status_code == 200, r.text
    assert _phones(sent) == ["+9100000A01"]
    assert "Yes, on Friday" in sent[0][1]


def test_status_only_change_sends_nothing(sent):
    w = _world()
    rid = _req(w)
    client.patch(f"/parent-requests/{rid}", headers=w["tha"], json={"status": "seen"})
    client.patch(f"/institute/parent-requests/{rid}", headers=w["ih"], json={"status": "resolved"})
    assert sent == []


def test_admin_reply_notifies_the_parent_and_the_batch_teachers(sent):
    w = _world()
    rid = _req(w)
    r = client.patch(f"/institute/parent-requests/{rid}", headers=w["ih"], json={"reply": "We will call you."})
    assert r.status_code == 200, r.text
    assert sorted(_phones(sent)) == sorted(["+9100000A01", _phone_of(Teacher, w["ta"])])
    assert _phone_of(Teacher, w["tb"]) not in _phones(sent)


def test_admin_reply_on_unstaffed_batch_notifies_just_the_parent(sent):
    w = _world()
    rid = _req(w, "sb")
    client.patch(f"/institute/parent-requests/{rid}", headers=w["ih"], json={"reply": "ok"})
    assert _phones(sent) == ["+9100000B01"]


def test_reply_to_a_parent_without_a_phone_does_not_crash(sent):
    w = _world()
    _set(Student, w["sa"], parent_phone=None)
    rid = _req(w)
    assert client.patch(f"/parent-requests/{rid}", headers=w["tha"], json={"reply": "hi"}).status_code == 200
    assert sent == []


# ------------------------------- admin announcements -> teachers -------------------------------
def test_admin_batch_announcement_notifies_that_batchs_teachers(sent):
    w = _world()
    r = client.post("/institute/announcements", headers=w["ih"], json={"title": "Holiday", "body": "Closed Monday", "batch_id": w["a"]})
    assert r.status_code == 200, r.text
    assert r.json()["batch_name"] == "A"
    assert _phones(sent) == [_phone_of(Teacher, w["ta"])]
    assert "Holiday" in sent[0][1]


def test_admin_institute_wide_announcement_notifies_every_teacher(sent):
    w = _world()
    r = client.post("/institute/announcements", headers=w["ih"], json={"title": "All hands", "body": "Meeting"})
    assert r.status_code == 200
    assert sorted(_phones(sent)) == sorted([_phone_of(Teacher, w["ta"]), _phone_of(Teacher, w["tb"])])


def test_admin_announcements_list_delete_and_isolation(sent):
    w = _world()
    aid = client.post("/institute/announcements", headers=w["ih"], json={"title": "T", "body": "B"}).json()["id"]
    assert [x["id"] for x in client.get("/institute/announcements", headers=w["ih"]).json()] == [aid]
    other, oh = mk_institute(trial=True)
    assert client.get("/institute/announcements", headers=oh).json() == []
    assert client.delete(f"/institute/announcements/{aid}", headers=oh).status_code == 404
    other_batch = _mk(Batch, institute_id=other, name="X")
    assert client.post("/institute/announcements", headers=w["ih"], json={"title": "T", "body": "B", "batch_id": other_batch}).status_code == 404
    assert client.post("/institute/announcements", headers=w["tha"], json={"title": "T", "body": "B"}).status_code in (401, 403)
    assert client.delete(f"/institute/announcements/{aid}", headers=w["ih"]).status_code == 200
    assert client.get("/institute/announcements", headers=w["ih"]).json() == []


def test_deliveries_are_logged_and_a_failing_send_does_not_break_the_request(sent, monkeypatch):
    w = _world()
    rid = _req(w)
    monkeypatch.setattr(events, "notify", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    r = client.patch(f"/parent-requests/{rid}", headers=w["tha"], json={"reply": "hello"})
    assert r.status_code == 200 and r.json()["status"] == "resolved"        # the reply is saved regardless
    monkeypatch.setattr(events, "notify", lambda p, m, t=None, params=None: "whatsapp")
    rid2 = _req(w)
    client.patch(f"/parent-requests/{rid2}", headers=w["tha"], json={"reply": "second"})
    db = SessionLocal()
    n = db.query(NotificationLog).filter(NotificationLog.recipient_phone == "+9100000A01", NotificationLog.institute_id == w["iid"]).count()
    db.close()
    assert n >= 1


def test_parents_see_admin_announcements_for_their_batch_only(sent):
    w = _world()
    client.post("/institute/announcements", headers=w["ih"], json={"title": "AllSchool", "body": "x"})
    client.post("/institute/announcements", headers=w["ih"], json={"title": "OnlyA", "body": "x", "batch_id": w["a"]})
    client.post("/institute/announcements", headers=w["ih"], json={"title": "OnlyB", "body": "x", "batch_id": w["b"]})
    titles = sorted(a["title"] for a in client.get("/parents/announcements", headers=_parent_h(w["sa"])).json())
    assert titles == ["AllSchool", "OnlyA"]
