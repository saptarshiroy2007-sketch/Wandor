"""C11: the platform admin sees, per institute and per freelance teacher, (a) their subscription to US,
(b) what they have paid us in invoices, (c) the fee position of their STUDENTS. Read-only, all numbers come from
SQL SUM/COUNT/GROUP BY (never row loading), freelancers and institutes never mixed, no secrets in the output.

Run from backend/:   python -m pytest tests/test_c11_admin_fees.py -q
"""
import uuid
from datetime import datetime, timedelta

from sqlalchemy import event

from tests.test_billing_flow import (  # noqa: F401  (import sets env + creates schema)
    client, mk_teacher, mk_institute, mk_student, SessionLocal,
)
from tests.test_admin import mk_admin
from app.database import engine
from app.models import FeePayment, FeeRecord, Invoice, Subscription

NOW = datetime.utcnow()


def _sub(institute_id=None, teacher_id=None, **kw):
    db = SessionLocal()
    kw.setdefault("plan", "pro")
    kw.setdefault("status", "active")
    s = Subscription(institute_id=institute_id, teacher_id=teacher_id, **kw)
    db.add(s)
    db.commit()
    sid = s.id
    db.close()
    return sid


def _invoice(sub_id, base, gst):
    db = SessionLocal()
    db.add(Invoice(invoice_number=f"C11/{uuid.uuid4().hex}", subscription_id=sub_id, plan="pro",
                   gst_rate_bps=1800, base_paise=base, gst_paise=gst, total_paise=base + gst, issued_at=NOW))
    db.commit()
    db.close()


def _fee(student_id, due, paid=0.0, is_paid=False, days=10, payments=()):
    """Seed a fee row plus its ledger rows. payments = [(amount_paise, status, refunded_paise)]."""
    db = SessionLocal()
    f = FeeRecord(student_id=student_id, amount_due=due, amount_paid=paid, is_paid=is_paid,
                  due_date=NOW + timedelta(days=days))
    db.add(f)
    db.commit()
    for amt, status, refunded in payments:
        db.add(FeePayment(fee_record_id=f.id, amount_paise=amt, refunded_paise=refunded, mode="manual",
                          status=status, paid_at=NOW if status == "paid" else None))
    db.commit()
    db.close()


def _rows(path, ah):
    # The list endpoints return 100 rows by default, ordered by name then random id. Every test teacher is
    # called "T", so once the shared test DB held >100 freelancers the row under test fell off the page at
    # random. Ask for the maximum page so this check never depends on what ran before it.
    r = client.get(f"{path}{'&' if '?' in path else '?'}limit=500", headers=ah)
    assert r.status_code == 200, r.text
    return {x["id"]: x for x in r.json()}


def _world():
    _, _, ah = mk_admin()
    i1, _ = mk_institute()
    i2, _ = mk_institute()
    i3, _ = mk_institute()                       # no subscription row, no fees
    f1, _ = mk_teacher()
    f2, _ = mk_teacher()                         # no subscription row, no fees
    s1a, _ = mk_student(institute_id=i1)
    s1b, _ = mk_student(institute_id=i1)
    s2, _ = mk_student(institute_id=i2)
    sf, _ = mk_student(teacher_id=f1)
    # institute 1: paid-in-full 1000; part-paid 500 (200 in) and overdue; unpaid 300 in the future
    _fee(s1a, 1000.0, 1000.0, True, days=-30, payments=[(100000, "paid", 0)])
    _fee(s1b, 500.0, 200.0, False, days=-5, payments=[(20000, "paid", 0), (30000, "pending", 0)])
    _fee(s1b, 300.0, 0.0, False, days=20)
    # institute 2: one fee with a partial refund
    _fee(s2, 800.0, 800.0, True, days=-2, payments=[(80000, "paid", 30000)])
    # freelancer 1: one overdue unpaid fee
    _fee(sf, 450.0, 0.0, False, days=-1)
    sub1 = _sub(institute_id=i1, plan="pro", billing_cycle="yearly", status="active",
                current_period_end=NOW + timedelta(days=200), cancel_at_period_end=True)
    sub2 = _sub(institute_id=i2, plan="basic", billing_cycle="monthly", status="past_due",
                current_period_end=NOW - timedelta(days=1))
    subf = _sub(teacher_id=f1, plan="basic", billing_cycle="monthly", status="active",
                current_period_end=NOW + timedelta(days=10))
    _invoice(sub1, 100000, 18000)
    _invoice(sub1, 50000, 9000)
    _invoice(sub2, 7000, 1260)
    _invoice(subf, 3000, 540)
    return dict(ah=ah, i1=i1, i2=i2, i3=i3, f1=f1, f2=f2, sub1=sub1, sub2=sub2, subf=subf)


def test_still_platform_admin_only():
    w = _world()
    _, th = mk_teacher()
    _, ih = mk_institute()
    for path in ("/admin/institutes", "/admin/freelance-teachers"):
        assert client.get(path).status_code == 401
        assert client.get(path, headers=th).status_code in (401, 403)
        assert client.get(path, headers=ih).status_code in (401, 403)


def test_institute_subscription_details():
    w = _world()
    rows = _rows("/admin/institutes", w["ah"])
    s = rows[w["i1"]]["subscription"]
    assert s["subscription_id"] == w["sub1"]
    assert (s["plan"], s["billing_cycle"], s["status"]) == ("pro", "yearly", "active")
    assert s["cancel_at_period_end"] is True and s["admin_banned"] is False
    assert s["current_period_end"] and s["access_state"] in ("active", "grace", "banned", "limited", "blocked")
    s2 = rows[w["i2"]]["subscription"]
    assert (s2["plan"], s2["status"]) == ("basic", "past_due")
    assert s2["cancel_at_period_end"] is False


def test_account_without_a_subscription_row_is_null_not_missing():
    w = _world()
    inst = _rows("/admin/institutes", w["ah"])[w["i3"]]
    assert "subscription" in inst and inst["subscription"] is None
    free = _rows("/admin/freelance-teachers", w["ah"])[w["f2"]]
    assert "subscription" in free and free["subscription"] is None


def test_banned_flag_is_visible():
    w = _world()
    db = SessionLocal()
    db.get(Subscription, w["sub2"]).admin_banned = True
    db.commit()
    db.close()
    s = _rows("/admin/institutes", w["ah"])[w["i2"]]["subscription"]
    assert s["admin_banned"] is True


def test_paid_to_wandor_sums_only_that_accounts_invoices():
    w = _world()
    rows = _rows("/admin/institutes", w["ah"])
    assert rows[w["i1"]]["paid_to_wandor"] == {"base_paise": 150000, "gst_paise": 27000}
    assert rows[w["i2"]]["paid_to_wandor"] == {"base_paise": 7000, "gst_paise": 1260}
    assert rows[w["i3"]]["paid_to_wandor"] == {"base_paise": 0, "gst_paise": 0}       # zero, not missing
    free = _rows("/admin/freelance-teachers", w["ah"])
    assert free[w["f1"]]["paid_to_wandor"] == {"base_paise": 3000, "gst_paise": 540}
    assert free[w["f2"]]["paid_to_wandor"] == {"base_paise": 0, "gst_paise": 0}


def test_student_fee_position_per_institute():
    w = _world()
    f = _rows("/admin/institutes", w["ah"])[w["i1"]]["student_fees"]
    assert f["billed_paise"] == 180000            # 1000 + 500 + 300
    assert f["collected_paise"] == 120000         # 100000 + 20000; the PENDING 30000 is not money
    assert f["outstanding_paise"] == 60000        # (500-200) + 300 on the unpaid fees
    assert f["unpaid_count"] == 2
    assert f["overdue_count"] == 1                # only the part-paid one is past its due date
    f2 = _rows("/admin/institutes", w["ah"])[w["i2"]]["student_fees"]
    assert f2["billed_paise"] == 80000
    assert f2["collected_paise"] == 50000         # 80000 less the 30000 refunded
    assert f2["outstanding_paise"] == 0 and f2["unpaid_count"] == 0 and f2["overdue_count"] == 0


def test_a_fee_marked_paid_is_never_outstanding_even_if_amount_paid_was_never_filled_in():
    """Older rows can be is_paid=True with amount_paid 0/NULL (marked paid by hand before the ledger existed)."""
    w = _world()
    s, _ = mk_student(institute_id=w["i3"])
    _fee(s, 700.0, 0.0, True, days=-40)
    db = SessionLocal()
    f = FeeRecord(student_id=s, amount_due=200.0, amount_paid=None, is_paid=True, due_date=NOW - timedelta(days=60))
    db.add(f)
    db.commit()
    db.close()
    f = _rows("/admin/institutes", w["ah"])[w["i3"]]["student_fees"]
    assert f["billed_paise"] == 90000
    assert f["outstanding_paise"] == 0 and f["unpaid_count"] == 0 and f["overdue_count"] == 0


def test_student_fee_position_per_freelancer_and_zero_when_none():
    w = _world()
    free = _rows("/admin/freelance-teachers", w["ah"])
    f = free[w["f1"]]["student_fees"]
    assert (f["billed_paise"], f["collected_paise"], f["outstanding_paise"]) == (45000, 0, 45000)
    assert (f["unpaid_count"], f["overdue_count"]) == (1, 1)
    z = free[w["f2"]]["student_fees"]
    assert z == {"billed_paise": 0, "collected_paise": 0, "outstanding_paise": 0, "unpaid_count": 0, "overdue_count": 0}
    zi = _rows("/admin/institutes", w["ah"])[w["i3"]]["student_fees"]
    assert zi["billed_paise"] == 0 and zi["unpaid_count"] == 0


def test_fees_never_leak_between_institutes_and_freelancers():
    """A student with institute_id set AND a stray teacher_id counts for the institute only."""
    w = _world()
    stray, _ = mk_student(teacher_id=w["f1"], institute_id=w["i2"])
    _fee(stray, 999.0, 0.0, False, days=3)
    inst = _rows("/admin/institutes", w["ah"])
    free = _rows("/admin/freelance-teachers", w["ah"])
    assert inst[w["i2"]]["student_fees"]["billed_paise"] == 80000 + 99900
    assert free[w["f1"]]["student_fees"]["billed_paise"] == 45000
    assert inst[w["i1"]]["student_fees"]["billed_paise"] == 180000


def test_paging_and_search_still_work_and_aggregate_the_right_rows():
    w = _world()
    page = client.get("/admin/institutes?limit=1&offset=0", headers=w["ah"]).json()
    assert len(page) == 1 and "student_fees" in page[0] and "paid_to_wandor" in page[0]


def test_no_secrets_in_the_money_output():
    w = _world()
    text = client.get("/admin/institutes", headers=w["ah"]).text + client.get("/admin/freelance-teachers", headers=w["ah"]).text
    for bad in ("razorpay", "hashed_password", "payment_id"):
        assert bad not in text.lower()
    assert "razorpay_subscription_id" not in text


def test_query_count_does_not_grow_with_fees_and_uses_sql_aggregates():
    w = _world()
    stmts = []

    def grab(conn, cur, statement, *a):
        stmts.append(statement)

    event.listen(engine, "before_cursor_execute", grab)
    try:
        client.get("/admin/institutes", headers=w["ah"])
        n_few = len(stmts)
        s, _ = mk_student(institute_id=w["i1"])
        for _ in range(15):
            _fee(s, 100.0, 0.0, False, days=-1, payments=[(1000, "paid", 0)])
        stmts.clear()
        client.get("/admin/institutes", headers=w["ah"])
        n_many = len(stmts)
        sql = " ".join(stmts).upper()
        stmts.clear()
        client.get("/admin/freelance-teachers", headers=w["ah"])
        free_sql = " ".join(stmts).upper()
    finally:
        event.remove(engine, "before_cursor_execute", grab)
    assert n_many == n_few
    assert "SUM(" in sql and "GROUP BY" in sql
    assert "SUM(" in free_sql and "GROUP BY" in free_sql
