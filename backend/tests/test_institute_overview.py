"""Institute dashboard home: GET /institute/overview (live numbers, scoped to one institute).

Run from backend/:   python -m pytest tests/test_institute_overview.py -q
"""
from datetime import timedelta

from tests.test_billing_flow import (  # noqa: F401  (import sets env + creates schema)
    client, mk_teacher, mk_institute, mk_student, SessionLocal,
)
from app.models import (
    Batch, ClassSession, ClassStatus, FeeRecord, FeePayment, AttendanceRecord, Announcement, Student,
)
from app.timeutil import utcnow


def _batch(iid, name):
    db = SessionLocal()
    b = Batch(institute_id=iid, name=name)
    db.add(b)
    db.commit()
    bid = b.id
    db.close()
    return bid


def _fee(student_id, due=1000.0, paid=0.0, days_from_now=10, payment_paise=None, mode="manual"):
    db = SessionLocal()
    f = FeeRecord(student_id=student_id, amount_due=due, amount_paid=paid, is_paid=paid >= due,
                  due_date=utcnow() + timedelta(days=days_from_now))
    db.add(f)
    db.flush()
    if payment_paise:
        db.add(FeePayment(fee_record_id=f.id, amount_paise=payment_paise, mode=mode, status="paid", paid_at=utcnow()))
    db.commit()
    db.close()


def _cls(iid, bid, start_off_h, dur_h=1, status=ClassStatus.scheduled, subject="Physics"):
    db = SessionLocal()
    c = ClassSession(institute_id=iid, batch_id=bid, subject=subject, status=status,
                     start_time=utcnow() + timedelta(hours=start_off_h),
                     end_time=utcnow() + timedelta(hours=start_off_h + dur_h))
    db.add(c)
    db.commit()
    cid = c.id
    db.close()
    return cid


def _mark(iid, cid, sid, present=True):
    db = SessionLocal()
    db.add(AttendanceRecord(institute_id=iid, class_session_id=cid, student_id=sid, present=present))
    db.commit()
    db.close()


def test_overview_requires_institute_admin():
    assert client.get("/institute/overview").status_code in (401, 403)
    _, th = mk_teacher(trial=True)
    assert client.get("/institute/overview", headers=th).status_code in (401, 403)


def test_empty_institute_is_all_zero_not_made_up():
    _, h = mk_institute(trial=True)
    r = client.get("/institute/overview", headers=h)
    assert r.status_code == 200
    d = r.json()
    assert (d["students"], d["teachers"], d["batches"]) == (0, 0, 0)
    assert d["fees_collected_ytd_paise"] == 0 and d["fees_pending_paise"] == 0 and d["overdue_fees"] == 0
    assert d["upcoming_classes"] == [] and d["recent_activity"] == [] and d["batch_breakdown"] == []
    assert len(d["trend"]) == 6 and all(m["attendance_pct"] is None and m["test_avg_pct"] is None for m in d["trend"])


def test_counts_fees_classes_trend_and_isolation():
    iid, h = mk_institute(trial=True)
    other_iid, other_h = mk_institute(trial=True)
    b1, b2 = _batch(iid, "JEE 12"), _batch(iid, "NEET 08")
    ob = _batch(other_iid, "Elsewhere")
    s1, _ = mk_student(institute_id=iid, batch_id=b1)
    s2, _ = mk_student(institute_id=iid, batch_id=b1)
    s3, _ = mk_student(institute_id=iid, batch_id=None)
    so, _ = mk_student(institute_id=other_iid, batch_id=ob)

    # fees: Rs 500 received (+ Rs 300 still owed on the same fee), one overdue unpaid fee, other institute's money ignored
    _fee(s1, due=800.0, paid=500.0, payment_paise=50000)
    _fee(s2, due=1000.0, paid=0.0, days_from_now=-3)
    _fee(so, due=9999.0, paid=9999.0, payment_paise=999900)

    live = _cls(iid, b1, start_off_h=-0.5, dur_h=1)       # running now
    later = _cls(iid, b2, start_off_h=5)
    _cls(iid, b2, start_off_h=2, status=ClassStatus.cancelled)  # cancelled never listed
    _cls(iid, b2, start_off_h=-30)                         # already over
    _mark(iid, live, s1, True)
    _mark(iid, live, s2, False)

    db = SessionLocal()
    db.add(Announcement(institute_id=iid, title="Exam schedule", body="x"))
    db.commit()
    db.close()

    d = client.get("/institute/overview", headers=h).json()
    assert (d["students"], d["batches"]) == (3, 2)
    assert d["unassigned_students"] == 1
    assert d["fees_collected_ytd_paise"] == 50000
    assert d["fees_pending_paise"] == 30000 + 100000
    assert d["overdue_fees"] == 1

    ups = d["upcoming_classes"]
    assert [c["id"] for c in ups] == [live, later]
    assert ups[0]["is_live"] is True and ups[1]["is_live"] is False
    assert ups[0]["batch_name"] == "JEE 12" and ups[0]["start_time"].endswith("Z")

    assert d["trend"][-1]["attendance_pct"] == 50.0
    assert all(m["attendance_pct"] is None for m in d["trend"][:-1])

    by = {b["name"]: b["students"] for b in d["batch_breakdown"]}
    assert by == {"JEE 12": 2, "NEET 08": 0}

    kinds = {a["kind"] for a in d["recent_activity"]}
    assert {"fee", "notice", "attendance"} <= kinds
    assert not any("Elsewhere" in a["text"] for a in d["recent_activity"])

    # the other institute sees only its own numbers
    od = client.get("/institute/overview", headers=other_h).json()
    assert od["students"] == 1 and od["fees_collected_ytd_paise"] == 999900 and od["upcoming_classes"] == []


def test_refunds_reduce_collected():
    iid, h = mk_institute(trial=True)
    s, _ = mk_student(institute_id=iid)
    _fee(s, due=1000.0, paid=1000.0, payment_paise=100000)
    db = SessionLocal()
    p = db.query(FeePayment).join(FeeRecord, FeeRecord.id == FeePayment.fee_record_id).filter(FeeRecord.student_id == s).one()
    p.refunded_paise = 40000
    db.commit()
    db.close()
    assert client.get("/institute/overview", headers=h).json()["fees_collected_ytd_paise"] == 60000
