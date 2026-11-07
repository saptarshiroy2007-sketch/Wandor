"""Gap audit B6 messaging (rules agreed with the owner, 2026-11-05).

 1. Announcements carry a priority: "normal" (in-app only, no phone cost) or "important" (ALSO sent to the
    students' and parents' phones by WhatsApp/SMS, one message per phone, logged in notification_logs).
 2. Phone delivery is a per-account switch that only the PLATFORM ADMIN can flip (institute or freelance
    teacher), default OFF. Off = important notices still go in-app, nothing goes to phones.
 3. A teacher can message ONE parent (only for a student in their scope). In-app first; phone only when the
    parent has no login and the switch is on.
 4. A student can send their batch teachers a "please contact me" inquiry: in-app only, never a phone message.

Run from backend/:   python -m pytest tests/test_b6_messaging.py -q
"""
import pytest

from tests.test_billing_flow import (  # noqa: F401  (import sets env + creates schema)
    client, mk_teacher, mk_institute, mk_student, _parent_h, SessionLocal,
)
from tests.test_admin import mk_admin
from app.auth import hash_password
from app.models import (
    Announcement, Batch, DirectMessage, Institute, Notification, NotificationLog, Student, Teacher,
    TeacherBatchAssignment,
)
from app.services import events


@pytest.fixture(autouse=True)
def sent(monkeypatch):
    log = []
    monkeypatch.setattr(events, "notify", lambda phone, msg, template=None, params=None:
                        (log.append((phone, template, msg)) or "whatsapp"))
    return log


def _mk(model, **kw):
    db = SessionLocal()
    row = model(**kw)
    db.add(row)
    db.commit()
    rid = row.id
    db.close()
    return rid


def _set(model, rid, **kw):
    db = SessionLocal()
    row = db.get(model, rid)
    for k, v in kw.items():
        setattr(row, k, v)
    db.commit()
    db.close()


def _student(iid=None, tid=None, bid=None, parent_phone=None, parent_login=False, phone=None):
    sid, sh = mk_student(teacher_id=tid, institute_id=iid, batch_id=bid)
    kw = {"parent_phone": parent_phone}
    if phone:
        kw["phone"] = phone
    if parent_login:
        kw["parent_pin_hash"] = hash_password("4321")
    _set(Student, sid, **kw)
    return sid, sh


def _notes(role, rid, kind=None):
    db = SessionLocal()
    q = db.query(Notification).filter(Notification.recipient_role == role, Notification.recipient_id == rid)
    if kind:
        q = q.filter(Notification.kind == kind)
    out = q.all()
    db.close()
    return out


def _world(alerts=True):
    """Institute with batch A (teacher ta; students s1 [parent login], s2 [no parent login]) and batch B (tb, s3)."""
    iid, ih = mk_institute(trial=True)
    if alerts:
        _set(Institute, iid, phone_alerts_enabled=True)
    a = _mk(Batch, institute_id=iid, name="A")
    b = _mk(Batch, institute_id=iid, name="B")
    ta, tha = mk_teacher(institute_id=iid)
    tb, thb = mk_teacher(institute_id=iid)
    _mk(TeacherBatchAssignment, teacher_id=ta, batch_id=a)
    _mk(TeacherBatchAssignment, teacher_id=tb, batch_id=b)
    s1, s1h = _student(iid=iid, bid=a, parent_phone="+91111", parent_login=True, phone="+91211")
    s2, s2h = _student(iid=iid, bid=a, parent_phone="+91112", phone="+91212")
    s3, s3h = _student(iid=iid, bid=b, parent_phone="+91113", phone="+91213")
    return dict(iid=iid, ih=ih, a=a, b=b, ta=ta, tha=tha, tb=tb, thb=thb,
                s1=s1, s1h=s1h, s2=s2, s2h=s2h, s3=s3, s3h=s3h)


def _phones(sent):
    return sorted(p for p, _t, _m in sent)


# ======================= 1. priority =======================
def test_priority_defaults_to_normal_and_rejects_unknown_values():
    w = _world()
    r = client.post("/institute/announcements", headers=w["ih"], json={"title": "t", "body": "b"})
    assert r.status_code == 200 and r.json()["priority"] == "normal"
    bad = client.post("/institute/announcements", headers=w["ih"], json={"title": "t", "body": "b", "priority": "urgent!!"})
    assert bad.status_code == 422


def test_normal_notice_is_in_app_only_even_with_phone_alerts_on(sent):
    w = _world(alerts=True)
    r = client.post("/institute/announcements", headers=w["ih"], json={"title": "Test Monday", "body": "b", "priority": "normal"})
    assert r.status_code == 200
    assert not [x for x in sent if x[1] == "important_notice"]
    assert _notes("student", w["s1"], "announcement") and _notes("parent", w["s1"], "announcement")


def test_important_admin_notice_goes_to_student_and_parent_phones_of_the_whole_institute(sent):
    w = _world(alerts=True)
    r = client.post("/institute/announcements", headers=w["ih"],
                    json={"title": "Holiday", "body": "School closed Friday", "priority": "important"})
    assert r.status_code == 200 and r.json()["priority"] == "important"
    got = [x for x in sent if x[1] == "important_notice"]
    assert sorted(p for p, _t, _m in got) == sorted(["+91211", "+91212", "+91213", "+91111", "+91112", "+91113"])
    assert all("Holiday" in m for _p, _t, m in got)
    # in-app rows are written as well
    assert _notes("student", w["s1"], "announcement") and _notes("parent", w["s1"], "announcement")
    # every phone send is logged: that log is what quota / extra-message billing will count
    db = SessionLocal()
    assert db.query(NotificationLog).filter(NotificationLog.institute_id == w["iid"],
                                            NotificationLog.message.like("Important notice: Holiday%")).count() == 6
    db.close()


def test_important_batch_notice_reaches_only_that_batch(sent):
    w = _world(alerts=True)
    client.post("/institute/announcements", headers=w["ih"],
                json={"title": "PTM", "body": "b", "batch_id": w["a"], "priority": "important"})
    assert _phones([x for x in sent if x[1] == "important_notice"]) == sorted(["+91211", "+91212", "+91111", "+91112"])


def test_important_notice_with_alerts_off_stays_in_app_and_sends_nothing(sent):
    w = _world(alerts=False)
    r = client.post("/institute/announcements", headers=w["ih"],
                    json={"title": "Holiday", "body": "b", "priority": "important"})
    assert r.status_code == 200
    assert not [x for x in sent if x[1] == "important_notice"]
    assert _notes("student", w["s1"], "announcement") and _notes("parent", w["s1"], "announcement")


def test_same_phone_is_messaged_once(sent):
    w = _world(alerts=True)
    _set(Student, w["s2"], parent_phone="+91111")  # s1 and s2 share a parent phone (siblings)
    client.post("/institute/announcements", headers=w["ih"],
                json={"title": "Fee", "body": "b", "batch_id": w["a"], "priority": "important"})
    assert _phones([x for x in sent if x[1] == "important_notice"]).count("+91111") == 1


def test_important_teacher_notice_uses_the_institute_switch_and_only_their_batch(sent):
    w = _world(alerts=True)
    r = client.post("/announcements", headers=w["tha"],
                    json={"title": "Test", "body": "b", "batch_id": w["a"], "priority": "important"})
    assert r.status_code == 200 and r.json()["priority"] == "important"
    assert _phones([x for x in sent if x[1] == "important_notice"]) == sorted(["+91211", "+91212", "+91111", "+91112"])


def test_freelancer_notice_uses_their_own_switch(sent):
    tid, th = mk_teacher()
    _s, _ = _student(tid=tid, parent_phone="+91900", phone="+91901")
    client.post("/announcements", headers=th, json={"title": "Hello", "body": "b", "priority": "important"})
    assert not sent  # switch is off by default
    _set(Teacher, tid, phone_alerts_enabled=True)
    client.post("/announcements", headers=th, json={"title": "Hello2", "body": "b", "priority": "important"})
    assert _phones(sent) == ["+91900", "+91901"]


def test_another_institutes_switch_does_not_leak(sent):
    w = _world(alerts=False)
    other = _world(alerts=True)
    client.post("/institute/announcements", headers=w["ih"], json={"title": "X", "body": "b", "priority": "important"})
    assert not [x for x in sent if x[1] == "important_notice"]  # (the older phone notice to the institute's teachers is separate)
    assert other["iid"] != w["iid"]


def test_priority_is_listed_back_to_the_teacher_student_and_parent():
    w = _world()
    client.post("/institute/announcements", headers=w["ih"], json={"title": "Imp", "body": "b", "priority": "important"})
    assert client.get("/institute/announcements", headers=w["ih"]).json()[0]["priority"] == "important"
    assert client.get("/announcements", headers=w["tha"]).json()[0]["priority"] == "important"
    assert client.get("/students/me/announcements", headers=w["s1h"]).json()[0]["priority"] == "important"
    assert client.get("/parents/announcements", headers=_parent_h(w["s1"])).json()[0]["priority"] == "important"


# ======================= 2. platform-admin switch =======================
def test_platform_admin_flips_the_institute_switch_and_it_shows_in_the_directory():
    w = _world(alerts=False)
    _a, _p, ah = mk_admin()
    r = client.post(f"/admin/institutes/{w['iid']}/phone-alerts", headers=ah, json={"enabled": True})
    assert r.status_code == 200 and r.json()["phone_alerts_enabled"] is True
    rows = {i["id"]: i for i in client.get("/admin/institutes", headers=ah).json()}
    assert rows[w["iid"]]["phone_alerts_enabled"] is True
    client.post(f"/admin/institutes/{w['iid']}/phone-alerts", headers=ah, json={"enabled": False})
    rows = {i["id"]: i for i in client.get("/admin/institutes", headers=ah).json()}
    assert rows[w["iid"]]["phone_alerts_enabled"] is False


def test_platform_admin_flips_a_freelancers_switch():
    tid, _th = mk_teacher()
    _a, _p, ah = mk_admin()
    r = client.post(f"/admin/freelance-teachers/{tid}/phone-alerts", headers=ah, json={"enabled": True})
    assert r.status_code == 200 and r.json()["phone_alerts_enabled"] is True
    rows = {t["id"]: t for t in client.get("/admin/freelance-teachers", headers=ah).json()}
    assert rows[tid]["phone_alerts_enabled"] is True


def test_switch_is_platform_admin_only_and_default_off():
    w = _world(alerts=False)
    url = f"/admin/institutes/{w['iid']}/phone-alerts"
    for h in (w["ih"], w["tha"], w["s1h"], {}):
        assert client.post(url, headers=h, json={"enabled": True}).status_code in (401, 403)
    db = SessionLocal()
    assert db.get(Institute, w["iid"]).phone_alerts_enabled is False
    db.close()


def test_switch_unknown_ids_404_and_institute_teacher_is_not_a_freelancer():
    w = _world()
    _a, _p, ah = mk_admin()
    assert client.post("/admin/institutes/nope-not-a-uuid/phone-alerts", headers=ah, json={"enabled": True}).status_code == 404
    # an institute's teacher must not be switchable through the freelancer route
    assert client.post(f"/admin/freelance-teachers/{w['ta']}/phone-alerts", headers=ah, json={"enabled": True}).status_code == 404


def test_account_can_read_its_own_switch():
    w = _world(alerts=True)
    assert client.get("/institute/phone-alerts", headers=w["ih"]).json() == {"enabled": True}
    assert client.get("/phone-alerts", headers=w["tha"]).json() == {"enabled": True}  # institute teacher: the institute's
    tid, th = mk_teacher()
    assert client.get("/phone-alerts", headers=th).json() == {"enabled": False}


# ======================= 3. teacher -> one parent =======================
def test_teacher_messages_one_parent_in_app_when_the_parent_has_a_login(sent):
    w = _world()
    r = client.post("/parent-messages", headers=w["tha"],
                    json={"student_id": w["s1"], "body": "Aarav missed class today"})
    assert r.status_code == 200, r.text
    assert r.json()["student_id"] == w["s1"] and r.json()["body"] == "Aarav missed class today"
    assert _notes("parent", w["s1"], "teacher_message")
    assert not sent  # parent has a login: no phone message
    assert not _notes("parent", w["s2"])  # nobody else is told
    mine = client.get("/parents/messages", headers=_parent_h(w["s1"])).json()
    assert [m["body"] for m in mine] == ["Aarav missed class today"] and mine[0]["from_name"] == "T"


def test_parent_without_a_login_gets_a_phone_message_when_alerts_are_on(sent):
    w = _world(alerts=True)
    r = client.post("/parent-messages", headers=w["tha"], json={"student_id": w["s2"], "body": "Please meet me"})
    assert r.status_code == 200
    assert _phones(sent) == ["+91112"]
    assert not _notes("parent", w["s2"])  # no login: an in-app row would be unreadable


def test_parent_without_a_login_and_alerts_off_gets_nothing_but_the_message_is_saved(sent):
    w = _world(alerts=False)
    r = client.post("/parent-messages", headers=w["tha"], json={"student_id": w["s2"], "body": "Please meet me"})
    assert r.status_code == 200 and not sent
    db = SessionLocal()
    assert db.query(DirectMessage).filter(DirectMessage.student_id == w["s2"]).count() == 1
    db.close()


def test_teacher_cannot_message_a_parent_outside_their_scope():
    w = _world()
    assert client.post("/parent-messages", headers=w["tha"], json={"student_id": w["s3"], "body": "hi"}).status_code == 404
    other = _world()
    assert client.post("/parent-messages", headers=w["tha"], json={"student_id": other["s1"], "body": "hi"}).status_code == 404
    t2, t2h = mk_teacher()
    assert client.post("/parent-messages", headers=t2h, json={"student_id": w["s1"], "body": "hi"}).status_code == 404
    assert not _notes("parent", w["s3"]) and not _notes("parent", other["s1"])


def test_freelancer_messages_their_own_students_parent(sent):
    tid, th = mk_teacher()
    sid, _ = _student(tid=tid, parent_login=True, parent_phone="+91777")
    assert client.post("/parent-messages", headers=th, json={"student_id": sid, "body": "hello"}).status_code == 200
    assert _notes("parent", sid, "teacher_message")


def test_parent_message_validation_and_auth():
    w = _world()
    assert client.post("/parent-messages", headers=w["tha"], json={"student_id": w["s1"], "body": "   "}).status_code == 422
    assert client.post("/parent-messages", headers=w["tha"], json={"student_id": w["s1"], "body": "x" * 1501}).status_code == 422
    assert client.post("/parent-messages", headers=w["s1h"], json={"student_id": w["s1"], "body": "hi"}).status_code in (401, 403)
    assert client.post("/parent-messages", headers=w["ih"], json={"student_id": w["s1"], "body": "hi"}).status_code in (401, 403)
    assert client.post("/parent-messages", json={"student_id": w["s1"], "body": "hi"}).status_code == 401


def test_parent_sees_only_their_own_childs_messages():
    w = _world()
    client.post("/parent-messages", headers=w["tha"], json={"student_id": w["s1"], "body": "for s1"})
    client.post("/parent-messages", headers=w["tha"], json={"student_id": w["s2"], "body": "for s2"})
    assert [m["body"] for m in client.get("/parents/messages", headers=_parent_h(w["s1"])).json()] == ["for s1"]
    assert [m["body"] for m in client.get("/parents/messages", headers=_parent_h(w["s2"])).json()] == ["for s2"]


def test_teacher_lists_what_they_sent_scoped_to_their_students():
    w = _world()
    client.post("/parent-messages", headers=w["tha"], json={"student_id": w["s1"], "body": "one"})
    client.post("/parent-messages", headers=w["thb"], json={"student_id": w["s3"], "body": "two"})
    a = client.get("/parent-messages", headers=w["tha"]).json()
    assert [m["body"] for m in a] == ["one"]
    assert [m["body"] for m in client.get(f"/parent-messages?student_id={w['s1']}", headers=w["tha"]).json()] == ["one"]
    assert [m["body"] for m in client.get("/parent-messages", headers=w["thb"]).json()] == ["two"]


# ======================= 4. student inquiry =======================
def test_student_inquiry_notifies_the_batch_teachers_in_app_only(sent):
    w = _world(alerts=True)
    r = client.post("/students/me/inquiries", headers=w["s1h"], json={"body": "Please call me about the test"})
    assert r.status_code == 200, r.text
    assert _notes("teacher", w["ta"], "student_inquiry")
    assert not _notes("teacher", w["tb"])  # teacher of another batch is not told
    assert not sent  # never a phone message, even with alerts on


def test_teacher_inbox_shows_inquiries_for_their_batches_only():
    w = _world()
    client.post("/students/me/inquiries", headers=w["s1h"], json={"body": "from s1"})
    client.post("/students/me/inquiries", headers=w["s3h"], json={"body": "from s3"})
    a = client.get("/student-inquiries", headers=w["tha"]).json()
    assert [i["body"] for i in a] == ["from s1"] and a[0]["student_name"] == "Stu" and a[0]["student_id"] == w["s1"]
    assert [i["body"] for i in client.get("/student-inquiries", headers=w["thb"]).json()] == ["from s3"]
    t2, t2h = mk_teacher()
    assert client.get("/student-inquiries", headers=t2h).json() == []


def test_freelancer_gets_their_students_inquiry():
    tid, th = mk_teacher()
    sid, sh = _student(tid=tid)
    assert client.post("/students/me/inquiries", headers=sh, json={"body": "help"}).status_code == 200
    assert _notes("teacher", tid, "student_inquiry")
    assert [i["body"] for i in client.get("/student-inquiries", headers=th).json()] == ["help"]


def test_student_sees_their_own_inquiries_only():
    w = _world()
    client.post("/students/me/inquiries", headers=w["s1h"], json={"body": "mine"})
    client.post("/students/me/inquiries", headers=w["s2h"], json={"body": "theirs"})
    assert [i["body"] for i in client.get("/students/me/inquiries", headers=w["s1h"]).json()] == ["mine"]


def test_inquiry_needs_a_batch_with_a_teacher_and_is_validated_and_capped():
    iid, _ih = mk_institute(trial=True)
    nb, nbh = _student(iid=iid)  # institute student, no batch yet
    assert client.post("/students/me/inquiries", headers=nbh, json={"body": "hi"}).status_code == 400
    w = _world()
    assert client.post("/students/me/inquiries", headers=w["s1h"], json={"body": "  "}).status_code == 422
    assert client.post("/students/me/inquiries", headers=w["s1h"], json={"body": "x" * 1001}).status_code == 422
    assert client.post("/students/me/inquiries", headers=w["tha"], json={"body": "hi"}).status_code in (401, 403)
    assert client.post("/students/me/inquiries", headers=_parent_h(w["s1"]), json={"body": "hi"}).status_code in (401, 403)
    for _ in range(5):
        assert client.post("/students/me/inquiries", headers=w["s2h"], json={"body": "again"}).status_code == 200
    assert client.post("/students/me/inquiries", headers=w["s2h"], json={"body": "again"}).status_code == 429


def test_deleting_a_student_removes_their_messages_and_inquiries():
    w = _world()
    client.post("/parent-messages", headers=w["tha"], json={"student_id": w["s1"], "body": "m"})
    client.post("/students/me/inquiries", headers=w["s1h"], json={"body": "q"})
    r = client.delete(f"/institute/students/{w['s1']}", headers=w["ih"])
    assert r.status_code in (200, 204), r.text
    db = SessionLocal()
    assert db.query(DirectMessage).filter(DirectMessage.student_id == w["s1"]).count() == 0
    db.close()


def test_removing_a_teacher_keeps_the_messages_they_sent():
    w = _world()
    client.post("/parent-messages", headers=w["tha"], json={"student_id": w["s1"], "body": "kept"})
    r = client.delete(f"/institute/teachers/{w['ta']}", headers=w["ih"])
    assert r.status_code in (200, 204), r.text
    assert [m["body"] for m in client.get("/parents/messages", headers=_parent_h(w["s1"])).json()] == ["kept"]
