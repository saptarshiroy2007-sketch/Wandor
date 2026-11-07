"""Gap audit C12: the student's own attendance summary carries how many classes they were late for
(the student dashboard shows it). Run from backend/:   python -m pytest tests/test_c12_student_late.py -q"""
from datetime import timedelta

from tests.test_billing_flow import (  # noqa: F401  (import sets env + creates schema)
    client, mk_teacher, mk_student, SessionLocal,
)
from app.models import Batch, ClassSession, ClassStatus
from app.timeutil import utcnow


def test_student_summary_counts_late_as_present_and_reports_late_count():
    tid, th = mk_teacher()
    db = SessionLocal()
    b = Batch(teacher_id=tid, name="B")
    db.add(b); db.commit()
    bid = b.id
    ids = []
    for h in (5, 4, 3):  # three finished classes
        c = ClassSession(teacher_id=tid, batch_id=bid, subject="Maths", status=ClassStatus.scheduled,
                         start_time=utcnow() - timedelta(hours=h), end_time=utcnow() - timedelta(hours=h - 1))
        db.add(c); db.commit(); ids.append(c.id)
    db.close()
    sid, sh = mk_student(teacher_id=tid, batch_id=bid)
    for cid, (present, late) in zip(ids, [(True, True), (True, False), (False, False)]):
        r = client.post("/attendance/mark", headers=th, json={"class_session_id": cid, "marks": [
            {"student_id": sid, "present": present, "late": late}]})
        assert r.status_code == 200, r.text
    r = client.get("/attendance/me/summary", headers=sh)
    assert r.status_code == 200, r.text
    s = r.json()
    assert (s["total_classes"], s["present_count"], s["late_count"]) == (3, 2, 1)
