"""Roles plan step 1: an institute teacher is limited to their ASSIGNED batches on every
read/write path, gets 403 on money, and cannot change structure. Freelancers are untouched.

Run from backend/:   python -m pytest tests/test_roles_scoping.py -q
"""
from datetime import datetime, timedelta

from tests.test_billing_flow import (  # noqa: F401  (import sets env + creates schema)
    client, mk_teacher, mk_institute, mk_student, _parent_h, SessionLocal,
)
from app import ratelimit
from app.models import (
    Announcement, AttendanceRecord, Batch, ClassSession, FeeRecord, ParentRequest,
    Question, Teacher, TeacherBatchAssignment, Test, TestType,
)


def _world():
    """One institute, batches A and B, teacher ta assigned only to A, teacher tb only to B."""
    iid, ih = mk_institute(trial=True)
    db = SessionLocal()
    A, B = Batch(institute_id=iid, name="A"), Batch(institute_id=iid, name="B")
    db.add_all([A, B])
    db.commit()
    a, b = A.id, B.id
    db.close()
    ta, tha = mk_teacher(institute_id=iid)
    tb, thb = mk_teacher(institute_id=iid)
    db = SessionLocal()
    db.add_all([TeacherBatchAssignment(teacher_id=ta, batch_id=a),
                TeacherBatchAssignment(teacher_id=tb, batch_id=b)])
    db.commit()
    db.close()
    sa, _ = mk_student(institute_id=iid, batch_id=a)
    sb, _ = mk_student(institute_id=iid, batch_id=b)
    s0, _ = mk_student(institute_id=iid, batch_id=None)
    db = SessionLocal()
    now = datetime.utcnow()
    ca = ClassSession(institute_id=iid, teacher_id=ta, batch_id=a, subject="MathA",
                      start_time=now - timedelta(hours=2), end_time=now - timedelta(hours=1))
    cb = ClassSession(institute_id=iid, teacher_id=tb, batch_id=b, subject="MathB",
                      start_time=now - timedelta(hours=2), end_time=now - timedelta(hours=1))
    tsa = Test(institute_id=iid, teacher_id=ta, title="TestA", test_type=TestType.mcq_auto, duration_minutes=10, batch_id=a)
    tsb = Test(institute_id=iid, teacher_id=tb, title="TestB", test_type=TestType.mcq_auto, duration_minutes=10, batch_id=b)
    tsn = Test(institute_id=iid, teacher_id=None, title="TestAll", test_type=TestType.mcq_auto, duration_minutes=10, batch_id=None)
    ann_a = Announcement(institute_id=iid, teacher_id=ta, batch_id=a, title="AnnA", body="x")
    ann_b = Announcement(institute_id=iid, teacher_id=tb, batch_id=b, title="AnnB", body="x")
    ann_n = Announcement(institute_id=iid, teacher_id=None, batch_id=None, title="AnnAll", body="x")
    ra = ParentRequest(institute_id=iid, student_id=sa, kind="message", body="hi A")
    rb = ParentRequest(institute_id=iid, student_id=sb, kind="message", body="hi B")
    fee_a = FeeRecord(student_id=sa, amount_due=100, due_date=now + timedelta(days=2))
    db.add_all([ca, cb, tsa, tsb, tsn, ann_a, ann_b, ann_n, ra, rb, fee_a])
    db.commit()
    w = dict(iid=iid, ih=ih, a=a, b=b, ta=ta, tha=tha, tb=tb, thb=thb, sa=sa, sb=sb, s0=s0,
             ca=ca.id, cb=cb.id, tsa=tsa.id, tsb=tsb.id, tsn=tsn.id,
             ann_a=ann_a.id, ann_b=ann_b.id, ra=ra.id, rb=rb.id, fee_a=fee_a.id)
    db.add(Question(test_id=tsb.id, text="q", option_a="1", option_b="2", option_c="3", option_d="4", correct_option="a"))
    db.commit()
    db.close()
    return w


# ---------------- reads: batch B is invisible to the batch-A teacher ----------------
def test_roster_and_batches_are_limited_to_assigned_batches():
    w = _world()
    ids = [s["id"] for s in client.get("/students", headers=w["tha"]).json()]
    assert ids == [w["sa"]]                                       # not sb, not the batch-less student
    assert [s["id"] for s in client.get(f"/students?batch_id={w['b']}", headers=w["tha"]).json()] == []
    assert [b["id"] for b in client.get("/batches", headers=w["tha"]).json()] == [w["a"]]
    assert client.get(f"/students/{w['sa']}", headers=w["tha"]).status_code == 200
    for sid in (w["sb"], w["s0"]):
        assert client.get(f"/students/{sid}", headers=w["tha"]).status_code == 404
        assert client.get(f"/students/{sid}/tests", headers=w["tha"]).status_code == 404
        assert client.post(f"/students/{sid}/set-password", headers=w["tha"], json={"password": "newpw12"}).status_code == 404
        assert client.get(f"/attendance/student/{sid}/summary", headers=w["tha"]).status_code == 404


def test_classes_and_attendance_are_limited():
    w = _world()
    assert [c["id"] for c in client.get("/classes", headers=w["tha"]).json()] == [w["ca"]]
    assert client.post(f"/classes/{w['cb']}/cancel", headers=w["tha"], json={"reason": "x"}).status_code == 404
    assert client.get(f"/attendance/class/{w['cb']}", headers=w["tha"]).status_code == 404
    assert client.get(f"/attendance/batch/{w['b']}/analytics", headers=w["tha"]).status_code == 404
    # marking another batch's class, or another batch's student on my class
    r = client.post("/attendance/mark", headers=w["tha"],
                    json={"class_session_id": w["cb"], "marks": [{"student_id": w["sb"], "present": True}]})
    assert r.status_code == 404
    r = client.post("/attendance/mark", headers=w["tha"],
                    json={"class_session_id": w["ca"], "marks": [{"student_id": w["sb"], "present": True}]})
    assert r.status_code in (400, 404)
    r = client.post("/attendance/mark", headers=w["tha"],
                    json={"class_session_id": w["ca"], "marks": [{"student_id": w["sa"], "present": True}]})
    assert r.status_code == 200, r.text


def test_scheduling_a_class_needs_an_assigned_batch():
    w = _world()
    body = lambda bid: {"batch_id": bid, "subject": "S", "start_time": (datetime.utcnow() + timedelta(days=2)).isoformat(),
                        "end_time": (datetime.utcnow() + timedelta(days=2, hours=1)).isoformat()}
    assert client.post("/classes", headers=w["tha"], json=body(w["b"])).status_code == 404
    assert client.post("/classes", headers=w["tha"], json=body(w["a"])).status_code == 200


def test_tests_are_limited_and_creation_needs_an_assigned_batch():
    w = _world()
    assert [t["id"] for t in client.get("/tests", headers=w["tha"]).json()] == [w["tsa"]]
    assert client.get(f"/tests/{w['tsb']}/analytics", headers=w["tha"]).status_code == 404
    assert client.get(f"/tests/{w['tsb']}/ungraded", headers=w["tha"]).status_code == 404
    q = [{"text": "q", "option_a": "1", "option_b": "2", "option_c": "3", "option_d": "4", "correct_option": "a"}]
    mk = lambda bid: client.post("/tests/mcq", headers=w["tha"], json={"title": "T", "duration_minutes": 5, "batch_id": bid, "questions": q})
    assert mk(w["b"]).status_code == 404
    assert mk(None).status_code in (403, 404, 422)  # a batch-less test would be invisible to everyone but admin
    assert mk(w["a"]).status_code == 200


def test_announcements_are_limited_and_need_an_assigned_batch():
    w = _world()
    # B7 (2026-11-04): an institute teacher also sees the institute-wide notices (no batch); other batches stay hidden
    assert {a["title"] for a in client.get("/announcements", headers=w["tha"]).json()} == {"AnnA", "AnnAll"}
    assert client.delete(f"/announcements/{w['ann_b']}", headers=w["tha"]).status_code == 404
    mk = lambda bid: client.post("/announcements", headers=w["tha"], json={"title": "n", "body": "b", "batch_id": bid})
    assert mk(w["b"]).status_code == 404
    assert mk(None).status_code in (403, 404, 422)  # institute-wide announcements are the admin's
    assert mk(w["a"]).status_code == 200


def test_parent_inbox_is_per_teacher():
    w = _world()
    inbox = lambda h: [r["id"] for r in client.get("/parent-requests", headers=h).json()]
    assert inbox(w["tha"]) == [w["ra"]]
    assert inbox(w["thb"]) == [w["rb"]]
    assert client.patch(f"/parent-requests/{w['rb']}", headers=w["tha"], json={"status": "seen"}).status_code == 404
    assert client.patch(f"/parent-requests/{w['ra']}", headers=w["tha"], json={"status": "seen"}).status_code == 200


def test_unassigned_teacher_sees_nothing():
    w = _world()
    _, h = mk_teacher(institute_id=w["iid"])
    for path in ("/students", "/batches", "/classes", "/tests", "/parent-requests"):
        assert client.get(path, headers=h).json() == [], path
    # B7 (2026-11-04): the one exception is the institute-wide notices (no batch), which every teacher of the institute sees
    assert [a["title"] for a in client.get("/announcements", headers=h).json()] == ["AnnAll"]


def test_reassigning_batches_changes_visibility_immediately():
    w = _world()
    r = client.put(f"/institute/teachers/{w['ta']}/batches", headers=w["ih"], json={"batch_ids": [w["a"], w["b"]]})
    assert r.status_code == 200, r.text
    assert {s["id"] for s in client.get("/students", headers=w["tha"]).json()} == {w["sa"], w["sb"]}


# ---------------- money: institute teachers get 403 ----------------
def test_institute_teacher_gets_403_on_fees_and_billing():
    w = _world()
    h = w["tha"]
    assert client.get("/payments/due", headers=h).status_code == 403
    assert client.get("/payments/records", headers=h).status_code == 403
    assert client.post("/payments/fees", headers=h, json={"student_ids": [w["sa"]], "amount_due": 5, "due_date": "2030-01-01T00:00:00"}).status_code == 403
    assert client.post(f"/payments/fees/{w['fee_a']}/mark-paid", headers=h, json={}).status_code == 403
    assert client.delete(f"/payments/fees/{w['fee_a']}", headers=h).status_code == 403
    assert client.get("/payments/payout-status", headers=h).status_code == 403
    assert client.post("/payments/send-reminders-now", headers=h).status_code == 403
    assert client.get("/payments/receipts/anything", headers=h).status_code == 403
    for path in ("/billing/me", "/billing/invoices", "/billing/seller"):
        assert client.get(path, headers=h).status_code == 403, path
    assert client.post("/billing/subscribe", headers=h, json={"plan": "basic", "cycle": "monthly"}).status_code == 403
    # ... while the institute admin keeps both
    assert client.get("/billing/me", headers=w["ih"]).status_code == 200


# ---------------- structure: no add/delete students, no batch changes ----------------
def test_institute_teacher_cannot_change_structure():
    w = _world()
    h = w["tha"]
    assert client.post("/students", headers=h, json={"name": "N", "phone": "9876500001", "password": "pw1234", "batch_id": w["a"]}).status_code == 403
    assert client.delete(f"/students/{w['sa']}", headers=h).status_code == 403
    assert client.post("/students/bulk-import", headers=h, files={"file": ("s.csv", b"name,phone\nA,9222222221\n", "text/csv")}).status_code == 403
    assert client.post("/batches", headers=h, json={"name": "New"}).status_code == 403
    assert client.patch(f"/batches/{w['a']}", headers=h, json={"name": "Renamed"}).status_code == 403
    assert client.delete(f"/batches/{w['a']}", headers=h).status_code == 403
    assert client.get(f"/students/{w['sa']}", headers=h).status_code == 200  # still there


# ---------------- institute admin and freelancers are unchanged ----------------
def test_institute_admin_still_sees_everything():
    w = _world()
    ih = w["ih"]
    assert {b["id"] for b in client.get("/institute/batches", headers=ih).json()} >= {w["a"], w["b"]}


def test_freelancer_keeps_everything():
    tid, h = mk_teacher(trial=True)
    db = SessionLocal()
    b = Batch(teacher_id=tid, name="F")
    db.add(b)
    db.commit()
    bid = b.id
    db.close()
    r = client.post("/students", headers=h, json={"name": "N", "phone": "9876500002", "password": "pw1234", "batch_id": bid})
    assert r.status_code == 200, r.text
    assert client.post("/batches", headers=h, json={"name": "G"}).status_code == 200
    assert client.get("/payments/due", headers=h).status_code == 200
    assert client.get("/billing/me", headers=h).status_code == 200
    assert len(client.get("/students", headers=h).json()) == 1
    assert client.delete(f"/students/{r.json()['id']}", headers=h).status_code == 200


def test_freelancer_cannot_see_an_institutes_data():
    w = _world()
    _, h = mk_teacher(trial=True)
    for path in ("/students", "/batches", "/classes", "/tests", "/announcements", "/parent-requests"):
        assert client.get(path, headers=h).json() == [], path


# ---------------- is_owner is gone ----------------
def test_is_owner_flag_removed():
    assert not hasattr(Teacher, "is_owner")
    w = _world()
    r = client.post("/institute/teachers", headers=w["ih"],
                    json={"name": "X", "phone": "9876500003", "password": "pw12345", "is_owner": True})
    assert r.status_code == 200, r.text
    assert "is_owner" not in r.json()
    tid = r.json()["id"]
    from tests.test_billing_flow import create_access_token
    h = {"Authorization": f"Bearer {create_access_token(tid, 'teacher')}"}
    # a teacher created with a stray is_owner=true gets NO bypass
    assert client.get("/students", headers=h).json() == []
    assert client.get("/payments/due", headers=h).status_code == 403


# ---------------- UI hint: /auth/me tells the webapp which mode to render ----------------
def test_auth_me_exposes_institute_name_only_for_institute_teachers():
    w = _world()
    me = client.get("/auth/me", headers=w["tha"]).json()
    assert me["institute_id"] == w["iid"] and me["institute_name"] == "Inst"
    _, fh = mk_teacher(trial=True)
    me = client.get("/auth/me", headers=fh).json()
    assert me["institute_id"] is None and me["institute_name"] is None
