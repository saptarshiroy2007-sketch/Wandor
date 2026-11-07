"""Gap audit flows A1 + A2: the institute admin can run fees and look after students.

Run from backend/:   python -m pytest tests/test_institute_fees_students.py -q
"""
from datetime import datetime, timedelta

from tests.test_billing_flow import (  # noqa: F401  (import sets env + creates schema)
    client, mk_teacher, mk_institute, mk_student, SessionLocal,
)
from app.models import Batch, FeeRecord, Student


def _batch(iid, name="A"):
    db = SessionLocal()
    b = Batch(institute_id=iid, name=name)
    db.add(b)
    db.commit()
    bid = b.id
    db.close()
    return bid


def _due(days=5):
    return (datetime.utcnow() + timedelta(days=days)).isoformat()


def _world():
    iid, ih = mk_institute(trial=True)
    bid = _batch(iid)
    s1, h1 = mk_student(institute_id=iid, batch_id=bid)
    s2, h2 = mk_student(institute_id=iid, batch_id=bid)
    return dict(iid=iid, ih=ih, bid=bid, s1=s1, h1=h1, s2=s2, h2=h2)


# ----------------------------------- A1: fees -----------------------------------
def test_admin_creates_fees_for_a_batch_and_students_see_them():
    w = _world()
    r = client.post("/institute/fees", json={"batch_id": w["bid"], "amount": 1500, "due_date": _due(),
                                               "description": "Term 1"}, headers=w["ih"])
    assert r.status_code == 200 and r.json()["created_count"] == 2
    recs = client.get("/institute/fees/records", headers=w["ih"]).json()
    assert {x["student_id"] for x in recs} == {w["s1"], w["s2"]}
    mine = client.get("/payments/my-fees", headers=w["h1"]).json()["fees"]
    assert len(mine) == 1 and mine[0]["amount_due"] == 1500 and mine[0]["description"] == "Term 1"
    assert client.get("/institute/fees/records?paid=true", headers=w["ih"]).json() == []


def test_admin_records_part_payment_then_rest_gets_receipt_and_delete_rules():
    w = _world()
    client.post("/institute/fees", json={"student_ids": [w["s1"]], "amount": 1000, "due_date": _due()},
                headers=w["ih"])
    fee = client.get("/institute/fees/records", headers=w["ih"]).json()[0]
    r = client.post(f"/institute/fees/{fee['id']}/mark-paid", json={"amount": 400}, headers=w["ih"])
    assert r.status_code == 200 and r.json()["amount_paid"] == 400 and not r.json()["is_paid"]
    # too much is refused, the rest is accepted
    assert client.post(f"/institute/fees/{fee['id']}/mark-paid", json={"amount": 900}, headers=w["ih"]).status_code == 400
    r = client.post(f"/institute/fees/{fee['id']}/mark-paid", headers=w["ih"])
    assert r.json()["is_paid"] and r.json()["amount_paid"] == 1000
    pid = r.json()["payments"][0]["id"]
    assert client.get(f"/institute/fees/receipts/{pid}", headers=w["ih"]).status_code == 200
    # a fee with money on it can't be deleted; an untouched one can
    assert client.delete(f"/institute/fees/{fee['id']}", headers=w["ih"]).status_code == 400
    client.post("/institute/fees", json={"student_ids": [w["s2"]], "amount": 50, "due_date": _due()}, headers=w["ih"])
    other = [x for x in client.get("/institute/fees/records", headers=w["ih"]).json() if x["student_id"] == w["s2"]][0]
    assert client.delete(f"/institute/fees/{other['id']}", headers=w["ih"]).status_code == 200


def test_fees_are_isolated_between_institutes_and_closed_to_other_roles():
    w, o = _world(), _world()
    client.post("/institute/fees", json={"student_ids": [w["s1"]], "amount": 700, "due_date": _due()}, headers=w["ih"])
    fee = client.get("/institute/fees/records", headers=w["ih"]).json()[0]
    # the other institute sees nothing and cannot touch it
    assert client.get("/institute/fees/records", headers=o["ih"]).json() == []
    assert client.post(f"/institute/fees/{fee['id']}/mark-paid", headers=o["ih"]).status_code == 404
    assert client.delete(f"/institute/fees/{fee['id']}", headers=o["ih"]).status_code == 404
    # ... and cannot create fees for our student or batch
    assert client.post("/institute/fees", json={"student_ids": [w["s1"]], "amount": 1, "due_date": _due()},
                       headers=o["ih"]).status_code == 404
    assert client.post("/institute/fees", json={"batch_id": w["bid"], "amount": 1, "due_date": _due()},
                       headers=o["ih"]).status_code == 404
    # institute teachers, freelancers, students and anonymous callers are all refused
    _, th = mk_teacher(institute_id=w["iid"])
    _, fh = mk_teacher(trial=True)
    for h in (th, fh, w["h1"], {}):
        assert client.get("/institute/fees/records", headers=h).status_code in (401, 403)
        assert client.post("/institute/fees", json={"student_ids": [w["s1"]], "amount": 1, "due_date": _due()},
                           headers=h).status_code in (401, 403)
    # the freelancer routes are still closed to the institute admin
    assert client.get("/payments/records", headers=w["ih"]).status_code in (401, 403)


def test_admin_payout_status_and_reminders_follow_the_plan():
    w = _world()
    assert client.get("/institute/fees/payout-status", headers=w["ih"]).status_code == 200
    ok = client.post("/institute/fees/send-reminders-now", headers=w["ih"])
    assert ok.status_code == 200 and "sent" in ok.json()
    # no trial / no plan = Free: reminders are a paid feature
    _, free_h = mk_institute(trial=False)
    assert client.post("/institute/fees/send-reminders-now", headers=free_h).status_code == 402


def test_reminders_only_sweep_the_admins_own_institute(monkeypatch):
    w, o = _world(), _world()
    for x in (w, o):
        db = SessionLocal()
        db.add(FeeRecord(student_id=x["s1"], amount_due=10, due_date=datetime.utcnow() - timedelta(days=1)))
        db.commit()
        db.close()
    sent = []
    import app.services.fee_reminders as fr
    monkeypatch.setattr(fr, "notify", lambda *a, **k: sent.append((a, k)) or True)
    res = client.post("/institute/fees/send-reminders-now", headers=w["ih"]).json()
    assert res["checked"] == 1


# ----------------------------------- A2: student upkeep -----------------------------------
def test_admin_can_edit_a_student_and_move_batch_but_not_across_institutes():
    w, o = _world(), _world()
    b2 = _batch(w["iid"], "B")
    r = client.patch(f"/institute/students/{w['s1']}", json={"name": "New Name", "parent_phone": "9876501234",
                                                              "batch_id": b2}, headers=w["ih"])
    assert r.status_code == 200
    body = r.json()
    assert body["name"] == "New Name" and body["batch_id"] == b2 and body["batch_name"] == "B"
    assert body["parent_phone"] and body["parent_phone"].endswith("9876501234")
    # null clears
    r = client.patch(f"/institute/students/{w['s1']}", json={"parent_phone": None, "batch_id": None}, headers=w["ih"])
    assert r.json()["parent_phone"] is None and r.json()["batch_id"] is None
    # untouched fields stay
    assert r.json()["name"] == "New Name"
    # another institute's batch is refused, another institute's student is a 404
    assert client.patch(f"/institute/students/{w['s1']}", json={"batch_id": o["bid"]}, headers=w["ih"]).status_code == 404
    assert client.patch(f"/institute/students/{w['s1']}", json={"name": "x"}, headers=o["ih"]).status_code == 404
    # empty name / phone refused
    assert client.patch(f"/institute/students/{w['s1']}", json={"name": None}, headers=w["ih"]).status_code == 422
    assert client.patch(f"/institute/students/{w['s1']}", json={"phone": None}, headers=w["ih"]).status_code == 422


def test_editing_phone_rejects_a_duplicate_within_the_institute_only():
    w, o = _world(), _world()
    db = SessionLocal()
    p2 = db.query(Student).filter(Student.id == w["s2"]).first().phone
    p_other = db.query(Student).filter(Student.id == o["s1"]).first().phone
    db.close()
    assert client.patch(f"/institute/students/{w['s1']}", json={"phone": p2}, headers=w["ih"]).status_code == 400
    # the same phone at ANOTHER institute is fine (phones are unique per institute)
    assert client.patch(f"/institute/students/{w['s1']}", json={"phone": p_other}, headers=w["ih"]).status_code == 200
    # keeping your own phone is not a clash
    assert client.patch(f"/institute/students/{w['s1']}", json={"phone": p_other}, headers=w["ih"]).status_code == 200


def test_admin_can_activate_parent_login_and_reset_student_pin():
    w, o = _world(), _world()
    db = SessionLocal()
    phone = db.query(Student).filter(Student.id == w["s1"]).first().phone
    db.close()
    login = lambda: client.post("/auth/parent-login", json={"student_phone": phone, "pin": "8765",
                                                             "institute_id": w["iid"]})
    assert login().status_code == 401  # no parent login yet
    assert client.post(f"/institute/students/{w['s1']}/set-parent-pin", json={"pin": "8765"}, headers=w["ih"]).status_code == 200
    assert login().status_code == 200
    assert client.post(f"/institute/students/{w['s1']}/set-password", json={"password": "5555"}, headers=w["ih"]).status_code == 200
    r = client.post("/auth/student-login", json={"phone": phone, "password": "5555", "institute_id": w["iid"]})
    assert r.status_code == 200
    # the list now reports the parent login
    row = [s for s in client.get("/institute/students", headers=w["ih"]).json() if s["id"] == w["s1"]][0]
    assert row["has_parent_login"] is True
    # another institute's admin cannot touch it
    assert client.post(f"/institute/students/{w['s1']}/set-parent-pin", json={"pin": "1111"}, headers=o["ih"]).status_code == 404
    assert client.post(f"/institute/students/{w['s1']}/set-password", json={"password": "1111"}, headers=o["ih"]).status_code == 404
    # too-short PIN refused
    assert client.post(f"/institute/students/{w['s1']}/set-parent-pin", json={"pin": "12"}, headers=w["ih"]).status_code == 422


def test_admin_student_detail_endpoints_are_scoped():
    w, o = _world(), _world()
    r = client.get(f"/institute/students/{w['s1']}/attendance-summary", headers=w["ih"])
    assert r.status_code == 200 and r.json()["total_classes"] == 0
    assert client.get(f"/institute/students/{w['s1']}/tests", headers=w["ih"]).json() == []
    assert client.get(f"/institute/students/{w['s1']}/attendance-summary", headers=o["ih"]).status_code == 404
    assert client.get(f"/institute/students/{w['s1']}/tests", headers=o["ih"]).status_code == 404
    _, th = mk_teacher(institute_id=w["iid"])
    assert client.get(f"/institute/students/{w['s1']}/tests", headers=th).status_code in (401, 403)
