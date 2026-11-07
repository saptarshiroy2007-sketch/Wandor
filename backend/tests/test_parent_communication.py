"""Announcements, parent messages / PTM requests, report PDF (migration 0020).

Run from backend/:   python -m pytest tests/test_parent_communication.py -q
"""
from tests.test_billing_flow import (  # noqa: F401  (import sets env + creates schema)
    client, mk_teacher, mk_institute, mk_student, _parent_h, SessionLocal,
)
from app import ratelimit
from app.models import Batch, Student


def _batch(teacher_id=None, institute_id=None, name="Class 10A"):
    db = SessionLocal()
    b = Batch(teacher_id=teacher_id, institute_id=institute_id, name=name)
    db.add(b)
    db.commit()
    bid = b.id
    db.close()
    return bid


def _student_in(batch_id, teacher_id=None, institute_id=None):
    return mk_student(teacher_id=teacher_id, institute_id=institute_id, batch_id=batch_id)[0]


def test_announcement_reaches_the_right_parents_only():
    tid, th = mk_teacher(trial=True)
    b1, b2 = _batch(teacher_id=tid, name="A"), _batch(teacher_id=tid, name="B")
    s1, s2 = _student_in(b1, teacher_id=tid), _student_in(b2, teacher_id=tid)
    # a different, unrelated teacher's student must never see these
    other_tid, _ = mk_teacher(trial=True)
    s_other = _student_in(None, teacher_id=other_tid)

    assert client.post("/announcements", headers=th, json={"title": "Holiday", "body": "No class Friday"}).status_code == 200
    r = client.post("/announcements", headers=th, json={"title": "Batch A test", "body": "Chapter 3", "batch_id": b1})
    assert r.status_code == 200 and r.json()["batch_name"] == "A"

    titles = lambda sid: [a["title"] for a in client.get("/parents/announcements", headers=_parent_h(sid)).json()]
    assert titles(s1) == ["Batch A test", "Holiday"]
    assert titles(s2) == ["Holiday"]
    assert titles(s_other) == []


def test_announcement_batch_must_be_in_teachers_scope_and_delete_is_scoped():
    tid, th = mk_teacher(trial=True)
    other_tid, oh = mk_teacher(trial=True)
    foreign = _batch(teacher_id=other_tid)
    assert client.post("/announcements", headers=th, json={"title": "x", "body": "y", "batch_id": foreign}).status_code == 404
    aid = client.post("/announcements", headers=th, json={"title": "x", "body": "y"}).json()["id"]
    assert client.delete(f"/announcements/{aid}", headers=oh).status_code == 404
    assert client.delete(f"/announcements/{aid}", headers=th).status_code == 200
    assert client.get("/announcements", headers=th).json() == []


def test_deleting_a_batch_removes_its_announcements():
    tid, th = mk_teacher(trial=True)
    b = _batch(teacher_id=tid)
    client.post("/announcements", headers=th, json={"title": "only A", "body": "z", "batch_id": b})
    assert client.delete(f"/batches/{b}", headers=th).status_code == 200
    assert client.get("/announcements", headers=th).json() == []


def test_parent_message_lands_in_teacher_inbox_and_reply_comes_back():
    ratelimit.reset()
    tid, th = mk_teacher(trial=True)
    sid = _student_in(_batch(teacher_id=tid), teacher_id=tid)
    ph = _parent_h(sid)

    r = client.post("/parents/requests", headers=ph, json={"kind": "message", "subject": "Maths", "body": "Is he keeping up?"})
    assert r.status_code == 200 and r.json()["status"] == "new"
    ratelimit.reset()
    r = client.post("/parents/requests", headers=ph, json={"kind": "ptm", "body": "Fees and progress", "preferred_time": "Saturday after 5"})
    assert r.status_code == 200 and r.json()["subject"] == "Parent-teacher meeting request"

    inbox = client.get("/parent-requests?status=new", headers=th).json()
    assert {i["kind"] for i in inbox} == {"message", "ptm"}
    assert inbox[0]["student_id"] == sid and inbox[0]["student_name"]

    rid = next(i["id"] for i in inbox if i["kind"] == "ptm")
    assert client.patch(f"/parent-requests/{rid}", headers=th, json={"status": "seen"}).json()["status"] == "seen"
    out = client.patch(f"/parent-requests/{rid}", headers=th, json={"reply": "Saturday 5:30 works"}).json()
    assert out["status"] == "resolved" and out["reply"]

    mine = {m["id"]: m for m in client.get("/parents/requests", headers=ph).json()}
    assert mine[rid]["reply"] == "Saturday 5:30 works" and mine[rid]["status"] == "resolved"
    assert len(client.get("/parent-requests?status=open", headers=th).json()) == 1
    assert client.patch(f"/parent-requests/{rid}", headers=th, json={}).status_code == 400


def test_parent_requests_are_scoped_to_the_childs_teacher_or_institute():
    ratelimit.reset()
    tid, th = mk_teacher(trial=True)
    other_tid, oh = mk_teacher(trial=True)
    sid = _student_in(None, teacher_id=tid)
    client.post("/parents/requests", headers=_parent_h(sid), json={"kind": "message", "body": "hello"})
    assert len(client.get("/parent-requests", headers=th).json()) == 1
    assert client.get("/parent-requests", headers=oh).json() == []
    rid = client.get("/parent-requests", headers=th).json()[0]["id"]
    assert client.patch(f"/parent-requests/{rid}", headers=oh, json={"status": "seen"}).status_code == 404

    # roles plan: institute inbox is PER TEACHER - only teachers assigned to the child's batch see it
    from app.models import TeacherBatchAssignment
    iid, _ = mk_institute(trial=True)
    t1, h1 = mk_teacher(institute_id=iid)
    t2, h2 = mk_teacher(institute_id=iid)
    t3, h3 = mk_teacher(institute_id=iid)
    bid = _batch(institute_id=iid, name="X")
    db = SessionLocal()
    db.add_all([TeacherBatchAssignment(teacher_id=t1, batch_id=bid), TeacherBatchAssignment(teacher_id=t2, batch_id=bid)])
    db.commit()
    db.close()
    s_inst = _student_in(bid, institute_id=iid)
    ratelimit.reset()
    client.post("/parents/requests", headers=_parent_h(s_inst), json={"kind": "message", "body": "hi team"})
    assert len(client.get("/parent-requests", headers=h1).json()) == 1
    assert len(client.get("/parent-requests", headers=h2).json()) == 1
    assert client.get("/parent-requests", headers=h3).json() == []  # teacher of no batch sees nothing


def test_parent_request_validation_limits_and_roles():
    ratelimit.reset()
    tid, th = mk_teacher(trial=True)
    sid = _student_in(None, teacher_id=tid)
    ph = _parent_h(sid)
    assert client.post("/parents/requests", headers=ph, json={"kind": "ptm", "body": "talk"}).status_code == 422  # no time
    assert client.post("/parents/requests", headers=ph, json={"kind": "message", "body": "   "}).status_code == 422
    assert client.post("/parents/requests", headers=ph, json={"kind": "spam", "body": "x"}).status_code == 422
    ratelimit.reset()  # the rejected posts above also count against the per-minute bucket
    for _ in range(3):
        assert client.post("/parents/requests", headers=ph, json={"kind": "message", "body": "x"}).status_code == 200
    assert client.post("/parents/requests", headers=ph, json={"kind": "message", "body": "x"}).status_code == 429  # 3 / min
    # a teacher token can't send as a parent, and a parent token can't read the teacher inbox
    assert client.post("/parents/requests", headers=th, json={"kind": "message", "body": "x"}).status_code in (401, 403)
    assert client.get("/parent-requests", headers=ph).status_code in (401, 403)
    assert client.post("/announcements", headers=ph, json={"title": "t", "body": "b"}).status_code in (401, 403)


def test_open_request_cap():
    tid, th = mk_teacher(trial=True)
    sid = _student_in(None, teacher_id=tid)
    ph = _parent_h(sid)
    for _ in range(10):
        ratelimit.reset()
        assert client.post("/parents/requests", headers=ph, json={"kind": "message", "body": "x"}).status_code == 200
    ratelimit.reset()
    assert client.post("/parents/requests", headers=ph, json={"kind": "message", "body": "x"}).status_code == 400


def test_deleting_a_student_removes_their_requests():
    ratelimit.reset()
    tid, th = mk_teacher(trial=True)
    sid = _student_in(None, teacher_id=tid)
    client.post("/parents/requests", headers=_parent_h(sid), json={"kind": "message", "body": "x"})
    assert client.delete(f"/students/{sid}", headers=th).status_code == 200
    assert client.get("/parent-requests", headers=th).json() == []


def test_report_pdf_downloads_and_needs_a_parent_token():
    tid, th = mk_teacher(trial=True)
    sid = _student_in(_batch(teacher_id=tid), teacher_id=tid)
    r = client.get("/parents/report", headers=_parent_h(sid))
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    assert r.content.startswith(b"%PDF") and "attachment" in r.headers["content-disposition"]
    assert client.get("/parents/report", headers=th).status_code in (401, 403)


# ---------------- Late attendance + monthly chart (migration 0021) ----------------
def _class_and_marks(th, tid, batch_id, student_ids, days_ago, marks):
    """Create a past class for the batch and mark it. marks: {student_id: (present, late)}."""
    from datetime import datetime, timedelta
    from app.models import ClassSession
    db = SessionLocal()
    c = ClassSession(teacher_id=tid, batch_id=batch_id, subject="Maths",
                     start_time=datetime.utcnow() - timedelta(days=days_ago),
                     end_time=datetime.utcnow() - timedelta(days=days_ago) + timedelta(hours=1))
    db.add(c)
    db.commit()
    cid = c.id
    db.close()
    r = client.post("/attendance/mark", headers=th, json={"class_session_id": cid, "marks": [
        {"student_id": sid, "present": p, "late": l} for sid, (p, l) in marks.items()]})
    return cid, r


def test_late_mark_counts_as_present_and_shows_in_summary_and_monthly():
    ratelimit.reset()
    tid, th = mk_teacher(trial=True)
    b = _batch(teacher_id=tid)
    sid = _student_in(b, teacher_id=tid)
    ph = _parent_h(sid)
    for days, marks in ((1, (True, False)), (2, (True, True)), (3, (False, False)), (4, (True, True))):
        _cid, r = _class_and_marks(th, tid, b, [sid], days, {sid: marks})
        assert r.status_code == 200, r.text
    s = client.get("/parents/attendance", headers=ph).json()
    assert (s["total_classes"], s["present_count"], s["late_count"], s["attendance_pct"]) == (4, 3, 2, 75.0)
    months = client.get("/parents/attendance/monthly?months=3", headers=ph).json()
    assert len(months) == 3 and months[-1]["month"] > months[0]["month"]
    assert sum(m["on_time"] for m in months) == 1 and sum(m["late"] for m in months) == 2 and sum(m["absent"] for m in months) == 1
    assert all(m["total"] == m["on_time"] + m["late"] + m["absent"] for m in months)


def test_late_needs_present_and_remark_clears_late():
    tid, th = mk_teacher(trial=True)
    b = _batch(teacher_id=tid)
    sid = _student_in(b, teacher_id=tid)
    cid, r = _class_and_marks(th, tid, b, [sid], 1, {sid: (False, True)})
    assert r.status_code == 422                                     # late without present is rejected
    cid, r = _class_and_marks(th, tid, b, [sid], 1, {sid: (True, True)})
    assert r.json()[0]["late"] is True
    r = client.post("/attendance/mark", headers=th, json={"class_session_id": cid, "marks": [{"student_id": sid, "present": False}]})
    assert r.json()[0]["present"] is False and r.json()[0]["late"] is False   # re-marking absent clears late
    r = client.post("/attendance/mark", headers=th, json={"class_session_id": cid, "marks": [{"student_id": sid, "present": True}]})
    assert r.json()[0]["late"] is False                                       # plain present = on time


def test_monthly_is_scoped_to_the_parents_child_and_validates_months():
    tid, th = mk_teacher(trial=True)
    b = _batch(teacher_id=tid)
    s1, s2 = _student_in(b, teacher_id=tid), _student_in(b, teacher_id=tid)
    _class_and_marks(th, tid, b, [s1, s2], 1, {s1: (True, False), s2: (False, False)})
    m1 = client.get("/parents/attendance/monthly", headers=_parent_h(s1)).json()
    m2 = client.get("/parents/attendance/monthly", headers=_parent_h(s2)).json()
    assert len(m1) == 6 and sum(m["absent"] for m in m1) == 0 and sum(m["absent"] for m in m2) == 1
    assert client.get("/parents/attendance/monthly?months=0", headers=_parent_h(s1)).status_code == 422
    assert client.get("/parents/attendance/monthly", headers=th).status_code in (401, 403)
