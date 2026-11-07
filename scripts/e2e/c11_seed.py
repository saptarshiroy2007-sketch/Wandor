"""C11 seed: what the platform admin sees about money. DB /tmp/e2e11.db. See README.md.
 - "Bright Minds": pro yearly (cancels at period end), 2 invoices, 3 fees (paid / part-paid overdue / future)
 - "Sunrise Academy": basic monthly past_due, 1 invoice, 1 fee with a partial refund
 - "Quiet Institute": NO subscription row, no fees
 - freelancer Kiran Rao: basic monthly, 1 overdue unpaid fee; freelancer Zoya Ali: nothing
 - platform admin 9000000001 / pw1234"""
import os, sys, uuid
from datetime import datetime, timedelta
os.environ["DATABASE_URL"] = "sqlite:////tmp/e2e11.db"; os.environ["JWT_SECRET"] = "e2e-secret"
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "backend"))
from app.database import SessionLocal, engine, Base
from app import models as m
from app.auth import hash_password

Base.metadata.create_all(bind=engine)
db = SessionLocal(); NOW = datetime.utcnow(); pw = hash_password("pw1234")
def inst(name, phone):
    i = m.Institute(name=name, owner_phone=phone, hashed_password=pw); db.add(i); db.commit(); return i
def tch(name, phone):
    t = m.Teacher(institute_id=None, name=name, phone=phone, hashed_password=pw); db.add(t); db.commit(); return t
def stu(i=None, t=None, n="S"):
    s = m.Student(institute_id=i.id if i else None, teacher_id=t.id if t else None, name=n, phone=str(uuid.uuid4().int)[:10],
                  hashed_password=pw); db.add(s); db.commit(); return s
def fee(s, due, paid, is_paid, days, pays=()):
    f = m.FeeRecord(student_id=s.id, amount_due=due, amount_paid=paid, is_paid=is_paid, due_date=NOW + timedelta(days=days)); db.add(f); db.commit()
    for amt, st, ref in pays:
        db.add(m.FeePayment(fee_record_id=f.id, amount_paise=amt, refunded_paise=ref, mode="manual", status=st, paid_at=NOW if st == "paid" else None))
    db.commit()
def sub(i=None, t=None, **kw):
    s = m.Subscription(institute_id=i.id if i else None, teacher_id=t.id if t else None, **kw); db.add(s); db.commit(); return s
def inv(s, base, gst):
    db.add(m.Invoice(invoice_number=f"E2E/{uuid.uuid4().hex}", subscription_id=s.id, plan=s.plan, gst_rate_bps=1800, base_paise=base, gst_paise=gst, total_paise=base + gst, issued_at=NOW)); db.commit()

bm = inst("Bright Minds", "9500000001"); sa = inst("Sunrise Academy", "9500000002"); inst("Quiet Institute", "9500000003")
a, b = stu(bm, n="A"), stu(bm, n="B"); c = stu(sa, n="C")
fee(a, 1000, 1000, True, -30, [(100000, "paid", 0)]); fee(b, 500, 200, False, -5, [(20000, "paid", 0), (30000, "pending", 0)]); fee(b, 300, 0, False, 20)
fee(c, 800, 800, True, -2, [(80000, "paid", 30000)])
s1 = sub(bm, plan="pro", billing_cycle="yearly", status="active", current_period_end=NOW + timedelta(days=200), cancel_at_period_end=True)
s2 = sub(sa, plan="basic", billing_cycle="monthly", status="past_due", current_period_end=NOW - timedelta(days=1))
inv(s1, 100000, 18000); inv(s1, 50000, 9000); inv(s2, 7000, 1260)
k = tch("Kiran Rao", "9100000009"); tch("Zoya Ali", "9100000010")
fee(stu(t=k, n="Solo"), 450, 0, False, -1)
sk = sub(t=k, plan="basic", billing_cycle="monthly", status="active", current_period_end=NOW + timedelta(days=10)); inv(sk, 3000, 540)
db.add(m.PlatformAdmin(phone="9000000001", hashed_password=pw)); db.commit()
print("seeded")
