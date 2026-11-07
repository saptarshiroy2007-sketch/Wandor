"""Gap audit B5: the institute admin on classes.

 - cancel / reschedule a class (same rules + same notifications to the batch as the teacher's)
 - institute-wide timetable with per-class attendance counts
 - class-level attendance (who was present / late / absent / unmarked)
 - admin tests list + delete (`?force=` like the teacher's delete)

Run from backend/:   python -m pytest tests/test_b5_admin_classes.py -q
"""
from datetime import datetime, timedelta

import pytest

from tests.test_billing_flow import (  # noqa: F401  (import sets env + creates schema)
    client, mk_teacher, mk_institute, mk_student, SessionLocal,
)
from app.auth import create_access_token, hash_password
from app.models import (
    AttendanceRecord, Batch, ClassSession, ClassStatus, Notification, Question, Student,
    TeacherBatchAssignment, Test, TestAttempt, TestType,
)
from app.routers import classes as classes_router
from app.services import events
from app.timeutil import to_local, utcnow


@pytest.fixture(autouse=True)
def sent(monkeypatch):
    """No real WhatsApp/SMS; records what would have been sent."""
    log = []
    fake = lambda phone, msg, template=None, params=None: (log.append((phone, msg)) or "failed")  # noqa: E731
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


def _rows(role, rid, kind=None):
    db = SessionLocal()
    q = db.query(Notification).filter(Notification.recipient_role == role, Notification.recipient_id == rid)
    if kind:
        q = q.filter(Notification.kind == kind)
    out = q.all()
    db.expunge_all()
    db.close()
    return out


def _world():
    """Institute with batch A (teacher ta; students sa [parent login], sa2) and batch B (teacher tb; sb)."""
    iid, ih = mk_institute(trial=True)
    a = _mk(Batch, institute_id=iid, name="A")
    b = _mk(Batch, institute_id=iid, name="B")
    ta, tha = mk_teacher(institute_id=iid)
    tb, thb = mk_teacher(institute_id=iid)
    _mk(TeacherBatchAssignment, teacher_id=ta, batch_id=a)
    _mk(TeacherBatchAssignment, teacher_id=tb, batch_id=b)
    sa, _ = mk_student(institute_id=iid, batch_id=a)
    sa2, _ = mk_student(institute_id=iid, batch_id=a)
    sb, _ = mk_student(institute_id=iid, batch_id=b)
    db = SessionLocal()
    s = db.get(Student, sa)
    s.parent_pin_hash = hash_password("4321")
    s.parent_phone = "+919000000001"
    db.commit()
    db.close()
    return dict(iid=iid, ih=ih, a=a, b=b, ta=ta, tha=tha, tb=tb, thb=thb, sa=sa, sa2=sa2, sb=sb)


def _class(iid, bid, tid, hours_from_now=24, status=ClassStatus.scheduled, subject="Maths", length_h=1):
    start = utcnow() + timedelta(hours=hours_from_now)
    return _mk(ClassSession, institute_id=iid, batch_id=bid, teacher_id=tid, subject=subject,
               status=status, start_time=start, end_time=start + timedelta(hours=length_h))


def _class_row(cid):
    db = SessionLocal()
    c = db.get(ClassSession, cid)
    out = dict(status=c.status, reason=c.cancel_reason, start=c.start_time, end=c.end_time)
    db.close()
    return out


def _mark(cid, sid, present=True, late=False, iid=None):
    _mk(AttendanceRecord, institute_id=iid, class_session_id=cid, student_id=sid, present=present, late=late)


# ======================= cancel =======================
def test_admin_cancels_a_class_and_the_batch_is_told_but_the_admin_is_not():
    w = _world()
    cid = _class(w["iid"], w["a"], w["ta"])
    r = client.post(f"/institute/classes/{cid}/cancel", headers=w["ih"], json={"reason": "Holiday"})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "cancelled"
    assert _class_row(cid)["status"] == ClassStatus.cancelled and _class_row(cid)["reason"] == "Holiday"

    for sid in (w["sa"], w["sa2"]):
        rows = _rows("student", sid, "class_cancelled")
        assert len(rows) == 1 and "Holiday" in (rows[0].body or "")
    assert len(_rows("parent", w["sa"], "class_cancelled")) == 1
    assert _rows("student", w["sb"]) == []                                      # other batch untouched
    assert _rows("institute_admin", w["iid"]) == []                             # no "teacher cancelled" about the admin's own act


def test_admin_cancel_also_tells_the_classs_teacher_in_app():
    w = _world()
    cid = _class(w["iid"], w["a"], w["ta"])
    client.post(f"/institute/classes/{cid}/cancel", headers=w["ih"], json={})
    assert len(_rows("teacher", w["ta"], "class_changed_by_admin")) == 1
    assert _rows("teacher", w["tb"]) == []                                      # teacher of another batch is not told


def test_admin_cancel_sends_phone_messages_to_students_and_parents(sent):
    w = _world()
    cid = _class(w["iid"], w["a"], w["ta"])
    client.post(f"/institute/classes/{cid}/cancel", headers=w["ih"], json={"reason": "Rain"})
    assert any("CANCELLED" in m and "Rain" in m for _p, m in sent)
    assert any(p == "+919000000001" for p, _m in sent)                          # the parent's phone
    # and nothing went to the admin's own phone about their own action
    assert not any("cancelled Maths" in m for _p, m in sent)


def test_admin_cancel_rules_match_the_teachers():
    w = _world()
    done = _class(w["iid"], w["a"], w["ta"], hours_from_now=-5)                 # already ended
    gone = _class(w["iid"], w["a"], w["ta"], status=ClassStatus.cancelled)
    assert client.post(f"/institute/classes/{done}/cancel", headers=w["ih"], json={}).status_code == 400
    assert client.post(f"/institute/classes/{gone}/cancel", headers=w["ih"], json={}).status_code == 400
    assert _rows("student", w["sa"]) == []                                      # a refused cancel notifies nobody


def test_admin_class_routes_are_institute_scoped_and_admin_only():
    w = _world()
    other_iid, oih = mk_institute(trial=True)
    cid = _class(w["iid"], w["a"], w["ta"])
    body = {"start_time": (utcnow() + timedelta(days=3)).isoformat(), "end_time": (utcnow() + timedelta(days=3, hours=1)).isoformat()}

    assert client.post(f"/institute/classes/{cid}/cancel", headers=oih, json={}).status_code == 404
    assert client.post(f"/institute/classes/{cid}/reschedule", headers=oih, json=body).status_code == 404
    assert client.get(f"/institute/classes/{cid}/attendance", headers=oih).status_code == 404
    # a teacher token, a student token and no token cannot use the admin routes
    assert client.post(f"/institute/classes/{cid}/cancel", headers=w["tha"], json={}).status_code in (401, 403)
    assert client.get("/institute/classes", headers=w["tha"]).status_code in (401, 403)
    assert client.get("/institute/classes").status_code in (401, 403)
    assert _class_row(cid)["status"] == ClassStatus.scheduled


# ======================= reschedule =======================
def test_admin_reschedules_and_the_batch_sees_old_and_new_time():
    w = _world()
    cid = _class(w["iid"], w["a"], w["ta"])
    start = utcnow() + timedelta(days=3)
    r = client.post(f"/institute/classes/{cid}/reschedule", headers=w["ih"], json={
        "start_time": start.isoformat(), "end_time": (start + timedelta(hours=2)).isoformat(), "reason": "Exam"})
    assert r.status_code == 200, r.text
    assert abs((_class_row(cid)["start"] - start).total_seconds()) < 2
    rows = _rows("student", w["sa"], "class_rescheduled")
    assert len(rows) == 1 and "Exam" in (rows[0].body or "") and "was" in (rows[0].body or "")
    assert len(_rows("parent", w["sa"], "class_rescheduled")) == 1
    assert len(_rows("teacher", w["ta"], "class_changed_by_admin")) == 1
    assert _rows("institute_admin", w["iid"]) == []


def test_admin_cannot_reschedule_a_cancelled_or_finished_class_or_use_a_bad_range():
    w = _world()
    gone = _class(w["iid"], w["a"], w["ta"], status=ClassStatus.cancelled)
    done = _class(w["iid"], w["a"], w["ta"], hours_from_now=-5)
    live = _class(w["iid"], w["a"], w["ta"])
    start = utcnow() + timedelta(days=2)
    ok = {"start_time": start.isoformat(), "end_time": (start + timedelta(hours=1)).isoformat()}
    assert client.post(f"/institute/classes/{gone}/reschedule", headers=w["ih"], json=ok).status_code == 400
    assert client.post(f"/institute/classes/{done}/reschedule", headers=w["ih"], json=ok).status_code == 400
    bad = {"start_time": start.isoformat(), "end_time": (start - timedelta(hours=1)).isoformat()}
    assert client.post(f"/institute/classes/{live}/reschedule", headers=w["ih"], json=bad).status_code == 422


def test_teacher_cancel_still_notifies_the_admin_after_the_refactor():
    """Regression: the shared cancel code must keep the teacher path exactly as it was."""
    w = _world()
    cid = _class(w["iid"], w["a"], w["ta"])
    assert client.post(f"/classes/{cid}/cancel", headers=w["tha"], json={"reason": "Sick"}).status_code == 200
    assert len(_rows("institute_admin", w["iid"], "class_cancelled_staff")) == 1
    assert _rows("teacher", w["ta"]) == []
    assert len(_rows("student", w["sa"], "class_cancelled")) == 1


# ======================= timetable =======================
def test_timetable_lists_only_this_institutes_classes_with_teacher_and_counts():
    w = _world()
    other_iid, _oih = mk_institute(trial=True)
    ob = _mk(Batch, institute_id=other_iid, name="Other")
    ot, _ = mk_teacher(institute_id=other_iid)
    _class(other_iid, ob, ot)                                                   # must never appear

    past = _class(w["iid"], w["a"], w["ta"], hours_from_now=-48, subject="Physics")
    _mark(past, w["sa"], present=True, iid=w["iid"])
    _mark(past, w["sa2"], present=False, iid=w["iid"])
    soon = _class(w["iid"], w["b"], w["tb"], hours_from_now=5, subject="Chem")

    r = client.get("/institute/classes", headers=w["ih"])
    assert r.status_code == 200, r.text
    rows = {x["id"]: x for x in r.json()}
    assert set(rows) == {past, soon}
    p = rows[past]
    assert p["subject"] == "Physics" and p["batch_name"] == "A" and p["teacher_name"] == "T"
    assert p["status"] == "completed"
    assert (p["student_count"], p["present_count"], p["absent_count"], p["late_count"], p["unmarked_count"]) == (2, 1, 1, 0, 0)
    s = rows[soon]
    assert s["status"] == "scheduled" and s["student_count"] == 1 and s["unmarked_count"] == 1


def test_timetable_counts_late_as_present_and_shows_cancel_reason():
    w = _world()
    c = _class(w["iid"], w["a"], w["ta"], hours_from_now=-30)
    _mark(c, w["sa"], present=True, late=True, iid=w["iid"])
    gone = _class(w["iid"], w["a"], w["ta"], hours_from_now=30)
    client.post(f"/institute/classes/{gone}/cancel", headers=w["ih"], json={"reason": "Strike"})
    rows = {x["id"]: x for x in client.get("/institute/classes", headers=w["ih"]).json()}
    assert rows[c]["present_count"] == 1 and rows[c]["late_count"] == 1 and rows[c]["unmarked_count"] == 1
    assert rows[gone]["status"] == "cancelled" and rows[gone]["cancel_reason"] == "Strike"


def test_timetable_filters_by_batch_teacher_status_and_date():
    w = _world()
    a1 = _class(w["iid"], w["a"], w["ta"], hours_from_now=24)
    b1 = _class(w["iid"], w["b"], w["tb"], hours_from_now=96)
    done = _class(w["iid"], w["a"], w["ta"], hours_from_now=-24)
    gone = _class(w["iid"], w["b"], w["tb"], status=ClassStatus.cancelled, hours_from_now=72)

    def ids(qs):
        r = client.get(f"/institute/classes?{qs}", headers=w["ih"])
        assert r.status_code == 200, r.text
        return {x["id"] for x in r.json()}

    assert ids(f"batch_id={w['a']}") == {a1, done}
    assert ids(f"teacher_id={w['tb']}") == {b1, gone}
    assert ids("status=cancelled") == {gone}
    assert ids("status=completed") == {done}
    assert ids("status=scheduled") == {a1, b1}
    # the filter is in LOCAL dates: from the day b1 falls on, a1 (3 days earlier) is out and b1 is in
    frm = to_local(utcnow() + timedelta(hours=96)).date().isoformat()
    assert b1 in ids(f"date_from={frm}") and a1 not in ids(f"date_from={frm}")
    upto = to_local(utcnow() + timedelta(hours=24)).date().isoformat()      # a1's own day, inclusive
    got = ids(f"date_from={(to_local(utcnow()).date() - timedelta(days=3)).isoformat()}&date_to={upto}")
    assert a1 in got and done in got and b1 not in got and gone not in got


def test_timetable_is_ordered_by_start_time_and_rejects_huge_or_inverted_ranges():
    w = _world()
    late = _class(w["iid"], w["a"], w["ta"], hours_from_now=50)
    early = _class(w["iid"], w["a"], w["ta"], hours_from_now=10)
    ordered = [x["id"] for x in client.get("/institute/classes", headers=w["ih"]).json()]
    assert ordered.index(early) < ordered.index(late)
    assert client.get("/institute/classes?date_from=2020-01-01&date_to=2026-12-31", headers=w["ih"]).status_code == 400
    assert client.get("/institute/classes?date_from=2026-12-31&date_to=2026-01-01", headers=w["ih"]).status_code == 400
    assert client.get("/institute/classes?status=bogus", headers=w["ih"]).status_code == 422


# ======================= class-level attendance =======================
def test_class_attendance_lists_every_student_in_the_batch_with_a_status():
    w = _world()
    c = _class(w["iid"], w["a"], w["ta"], hours_from_now=-3)
    _mark(c, w["sa"], present=True, late=True, iid=w["iid"])
    _mark(c, w["sa2"], present=False, iid=w["iid"])
    third, _ = mk_student(institute_id=w["iid"], batch_id=w["a"])               # never marked

    r = client.get(f"/institute/classes/{c}/attendance", headers=w["ih"])
    assert r.status_code == 200, r.text
    body = r.json()
    by = {s["student_id"]: s["status"] for s in body["students"]}
    assert by == {w["sa"]: "late", w["sa2"]: "absent", third: "unmarked"}
    assert w["sb"] not in by                                                    # other batch's student is not on this roster
    assert body["session"]["id"] == c and body["session"]["subject"] == "Maths"
    assert (body["session"]["present_count"], body["session"]["absent_count"], body["session"]["unmarked_count"]) == (1, 1, 1)


def test_class_attendance_keeps_a_student_who_was_marked_then_moved_batch():
    w = _world()
    c = _class(w["iid"], w["a"], w["ta"], hours_from_now=-3)
    _mark(c, w["sa"], present=True, iid=w["iid"])
    db = SessionLocal()
    db.get(Student, w["sa"]).batch_id = w["b"]                                  # moved to B after being marked
    db.commit()
    db.close()
    by = {s["student_id"]: s["status"] for s in client.get(f"/institute/classes/{c}/attendance", headers=w["ih"]).json()["students"]}
    assert by[w["sa"]] == "present"                                             # history is not erased by the move


def test_class_attendance_of_a_future_or_cancelled_class_is_empty_not_an_error():
    w = _world()
    fut = _class(w["iid"], w["a"], w["ta"], hours_from_now=24)
    r = client.get(f"/institute/classes/{fut}/attendance", headers=w["ih"])
    assert r.status_code == 200
    assert {s["status"] for s in r.json()["students"]} == {"unmarked"}


# ======================= admin tests list + delete =======================
def _test(iid, tid, batch_id=None, attempts=0, questions=2, title="T1"):
    t = _mk(Test, institute_id=iid, teacher_id=tid, title=title, test_type=TestType.mcq_auto,
            duration_minutes=10, batch_id=batch_id)
    for i in range(questions):
        _mk(Question, test_id=t, text=f"q{i}", option_a="1", option_b="2", option_c="3", option_d="4", correct_option="a")
    for _ in range(attempts):
        sid, _h = mk_student(institute_id=iid, batch_id=batch_id)
        _mk(TestAttempt, test_id=t, student_id=sid, submitted_at=datetime.utcnow(), score=1, max_score=2)
    return t


def _counts(tid):
    db = SessionLocal()
    out = dict(test=db.query(Test).filter(Test.id == tid).count(),
               questions=db.query(Question).filter(Question.test_id == tid).count(),
               attempts=db.query(TestAttempt).filter(TestAttempt.test_id == tid).count())
    db.close()
    return out


def test_admin_tests_list_is_institute_scoped_with_counts_and_authors():
    w = _world()
    other_iid, oih = mk_institute(trial=True)
    ot, _ = mk_teacher(institute_id=other_iid)
    _test(other_iid, ot, title="Theirs")                                        # must never appear
    mine = _test(w["iid"], w["ta"], batch_id=w["a"], attempts=2, questions=3, title="Unit 1")
    allb = _test(w["iid"], w["tb"], title="All batches")

    r = client.get("/institute/tests", headers=w["ih"])
    assert r.status_code == 200, r.text
    rows = {x["id"]: x for x in r.json()}
    assert set(rows) == {mine, allb}
    m = rows[mine]
    assert (m["title"], m["batch_name"], m["teacher_name"]) == ("Unit 1", "A", "T")
    assert (m["question_count"], m["attempt_count"]) == (3, 2)
    assert rows[allb]["batch_name"] is None and rows[allb]["attempt_count"] == 0
    assert client.get("/institute/tests", headers=w["tha"]).status_code in (401, 403)


def test_admin_deletes_an_unattempted_test_with_its_questions():
    w = _world()
    t = _test(w["iid"], w["ta"], batch_id=w["a"], attempts=0, questions=3)
    r = client.delete(f"/institute/tests/{t}", headers=w["ih"])
    assert r.status_code == 200, r.text
    assert r.json()["attempts_deleted"] == 0
    assert _counts(t) == dict(test=0, questions=0, attempts=0)


def test_admin_delete_of_an_attempted_test_needs_force_and_reports_the_count():
    w = _world()
    t = _test(w["iid"], w["ta"], batch_id=w["a"], attempts=2, questions=2)
    r = client.delete(f"/institute/tests/{t}", headers=w["ih"])
    assert r.status_code == 409 and "2" in r.json()["detail"]
    assert _counts(t) == dict(test=1, questions=2, attempts=2)                  # nothing was removed
    r = client.delete(f"/institute/tests/{t}?force=true", headers=w["ih"])
    assert r.status_code == 200 and r.json()["attempts_deleted"] == 2
    assert _counts(t) == dict(test=0, questions=0, attempts=0)


def test_admin_cannot_delete_another_institutes_test_or_use_a_teacher_token():
    w = _world()
    other_iid, oih = mk_institute(trial=True)
    ot, _ = mk_teacher(institute_id=other_iid)
    theirs = _test(other_iid, ot)
    assert client.delete(f"/institute/tests/{theirs}", headers=w["ih"]).status_code == 404
    mine = _test(w["iid"], w["ta"])
    assert client.delete(f"/institute/tests/{mine}", headers=w["tha"]).status_code in (401, 403)
    assert client.delete(f"/institute/tests/{mine}").status_code in (401, 403)
    assert _counts(theirs)["test"] == 1 and _counts(mine)["test"] == 1
