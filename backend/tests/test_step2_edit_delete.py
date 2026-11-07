"""Gap audit step 2: teacher-side edit student, institute-admin batch rename/delete,
and test delete (backend did not exist at all before this).

Run from backend/:   python -m pytest tests/test_step2_edit_delete.py -q
"""
from datetime import datetime

from tests.test_billing_flow import (  # noqa: F401  (import sets env + creates schema)
    client, mk_teacher, mk_institute, mk_student, SessionLocal,
)
from app.models import (
    Announcement, Batch, ClassSession, Question, Student, TeacherBatchAssignment, Test,
    TestAttempt, TestType,
)
from app.schemas import normalize_phone


def _batch(**kw):
    db = SessionLocal()
    b = Batch(**kw)
    db.add(b)
    db.commit()
    bid = b.id
    db.close()
    return bid


def _assign(teacher_id, batch_id):
    db = SessionLocal()
    db.add(TeacherBatchAssignment(teacher_id=teacher_id, batch_id=batch_id))
    db.commit()
    db.close()


def _student_row(sid):
    db = SessionLocal()
    s = db.query(Student).filter(Student.id == sid).first()
    out = dict(name=s.name, phone=s.phone, parent_phone=s.parent_phone, batch_id=s.batch_id)
    db.close()
    return out


def _mk_test(batch_id=None, teacher_id=None, institute_id=None, questions=2, attempts=0):
    db = SessionLocal()
    t = Test(institute_id=institute_id, teacher_id=teacher_id, title="T1",
             test_type=TestType.mcq_auto, duration_minutes=10, batch_id=batch_id)
    db.add(t)
    db.commit()
    for i in range(questions):
        db.add(Question(test_id=t.id, text=f"q{i}", option_a="1", option_b="2",
                        option_c="3", option_d="4", correct_option="a"))
    db.commit()
    tid = t.id
    db.close()
    for _ in range(attempts):
        sid, _h = mk_student(teacher_id=teacher_id, institute_id=institute_id, batch_id=batch_id)
        db = SessionLocal()
        db.add(TestAttempt(test_id=tid, student_id=sid, submitted_at=datetime.utcnow(),
                           score=1, max_score=2))
        db.commit()
        db.close()
    return tid


def _counts(test_id):
    db = SessionLocal()
    out = dict(
        test=db.query(Test).filter(Test.id == test_id).count(),
        questions=db.query(Question).filter(Question.test_id == test_id).count(),
        attempts=db.query(TestAttempt).filter(TestAttempt.test_id == test_id).count(),
    )
    db.close()
    return out


# ======================= teacher-side edit student =======================
def test_freelancer_edits_only_the_fields_sent():
    tid, th = mk_teacher()
    b1, b2 = _batch(teacher_id=tid, name="B1"), _batch(teacher_id=tid, name="B2")
    sid, _ = mk_student(teacher_id=tid, batch_id=b1)
    before = _student_row(sid)

    r = client.patch(f"/students/{sid}", headers=th, json={"name": "New Name"})
    assert r.status_code == 200, r.text
    row = _student_row(sid)
    assert row["name"] == "New Name"
    assert (row["phone"], row["batch_id"]) == (before["phone"], before["batch_id"])  # untouched

    r = client.patch(f"/students/{sid}", headers=th,
                     json={"phone": "9000011111", "parent_phone": "9000022222", "batch_id": b2})
    assert r.status_code == 200, r.text
    row = _student_row(sid)
    assert row["phone"] == normalize_phone("9000011111")
    assert row["parent_phone"] == normalize_phone("9000022222")
    assert row["batch_id"] == b2
    assert r.json()["batch_name"] == "B2"

    # null clears parent_phone and batch_id
    r = client.patch(f"/students/{sid}", headers=th, json={"parent_phone": None, "batch_id": None})
    assert r.status_code == 200, r.text
    row = _student_row(sid)
    assert row["parent_phone"] is None and row["batch_id"] is None


def test_freelancer_edit_rejects_empty_name_and_phone_and_bad_phone():
    tid, th = mk_teacher()
    sid, _ = mk_student(teacher_id=tid)
    assert client.patch(f"/students/{sid}", headers=th, json={"name": None}).status_code == 422
    assert client.patch(f"/students/{sid}", headers=th, json={"phone": None}).status_code == 422
    assert client.patch(f"/students/{sid}", headers=th, json={"phone": "12"}).status_code == 422


def test_freelancer_edit_phone_must_be_unique_in_own_roster_only():
    tid, th = mk_teacher()
    s1, _ = mk_student(teacher_id=tid)
    s2, _ = mk_student(teacher_id=tid)
    taken = _student_row(s2)["phone"]
    r = client.patch(f"/students/{s1}", headers=th, json={"phone": taken})
    assert r.status_code == 400
    assert _student_row(s1)["phone"] != taken

    # keeping your own phone is fine; another freelancer having the same number is fine
    own = _student_row(s1)["phone"]
    assert client.patch(f"/students/{s1}", headers=th, json={"phone": own}).status_code == 200
    other_tid, _oth = mk_teacher()
    mk_student(teacher_id=other_tid)
    r = client.patch(f"/students/{s1}", headers=th, json={"phone": "9000033333"})
    assert r.status_code == 200, r.text


def test_freelancer_cannot_edit_someone_elses_student_or_use_their_batch():
    tid, th = mk_teacher()
    other_tid, _oth = mk_teacher()
    foreign_student, _ = mk_student(teacher_id=other_tid)
    foreign_batch = _batch(teacher_id=other_tid, name="Theirs")
    mine, _ = mk_student(teacher_id=tid)

    assert client.patch(f"/students/{foreign_student}", headers=th, json={"name": "x"}).status_code == 404
    assert _student_row(foreign_student)["name"] == "Stu"
    assert client.patch(f"/students/{mine}", headers=th, json={"batch_id": foreign_batch}).status_code == 404
    assert _student_row(mine)["batch_id"] is None

    iid, _ih = mk_institute(trial=True)
    inst_student, _ = mk_student(institute_id=iid)
    assert client.patch(f"/students/{inst_student}", headers=th, json={"name": "x"}).status_code == 404


def test_institute_teacher_edits_name_and_parent_phone_only_in_assigned_batch():
    iid, _ih = mk_institute(trial=True)
    a, b = _batch(institute_id=iid, name="A"), _batch(institute_id=iid, name="B")
    ta, tha = mk_teacher(institute_id=iid)
    _assign(ta, a)
    sa, _ = mk_student(institute_id=iid, batch_id=a)
    sb, _ = mk_student(institute_id=iid, batch_id=b)
    before = _student_row(sa)

    r = client.patch(f"/students/{sa}", headers=tha, json={"name": "Fixed", "parent_phone": "9000044444"})
    assert r.status_code == 200, r.text
    row = _student_row(sa)
    assert row["name"] == "Fixed" and row["parent_phone"] == normalize_phone("9000044444")

    # phone (the student's login identity) and batch (structure) stay with the institute admin
    assert client.patch(f"/students/{sa}", headers=tha, json={"phone": "9000055555"}).status_code == 403
    assert client.patch(f"/students/{sa}", headers=tha, json={"batch_id": b}).status_code == 403
    assert client.patch(f"/students/{sa}", headers=tha, json={"batch_id": None}).status_code == 403
    row = _student_row(sa)
    assert (row["phone"], row["batch_id"]) == (before["phone"], a)

    # a student in a batch they don't teach is invisible: 404, not 403
    assert client.patch(f"/students/{sb}", headers=tha, json={"name": "x"}).status_code == 404
    assert _student_row(sb)["name"] == "Stu"


def test_edit_student_needs_a_teacher_login():
    tid, _th = mk_teacher()
    sid, sh = mk_student(teacher_id=tid)
    assert client.patch(f"/students/{sid}", json={"name": "x"}).status_code in (401, 403)
    assert client.patch(f"/students/{sid}", headers=sh, json={"name": "x"}).status_code in (401, 403)


# ======================= institute-admin batch rename / delete =======================
def test_institute_admin_renames_batch_everywhere():
    iid, ih = mk_institute(trial=True)
    a = _batch(institute_id=iid, name="10A")
    _batch(institute_id=iid, name="10B")

    r = client.patch(f"/institute/batches/{a}", headers=ih, json={"name": "10 Alpha"})
    assert r.status_code == 200, r.text
    assert r.json()["name"] == "10 Alpha"
    names = [b["name"] for b in client.get("/institute/batches", headers=ih).json()]
    assert "10 Alpha" in names and "10A" not in names

    # name clash (case-insensitive) -> 400; renaming to its own name is fine
    assert client.patch(f"/institute/batches/{a}", headers=ih, json={"name": "10b"}).status_code == 400
    assert client.patch(f"/institute/batches/{a}", headers=ih, json={"name": "10 Alpha"}).status_code == 200


def test_institute_batch_rename_and_delete_are_institute_scoped_and_admin_only():
    iid, ih = mk_institute(trial=True)
    other_iid, oih = mk_institute(trial=True)
    theirs = _batch(institute_id=other_iid, name="Theirs")
    mine = _batch(institute_id=iid, name="Mine")
    tid, th = mk_teacher(institute_id=iid)
    ftid, fth = mk_teacher()

    assert client.patch(f"/institute/batches/{theirs}", headers=ih, json={"name": "hijack"}).status_code == 404
    assert client.delete(f"/institute/batches/{theirs}", headers=ih).status_code == 404
    for h in (th, fth):  # teachers (institute or freelance) never use the admin routes
        assert client.patch(f"/institute/batches/{mine}", headers=h, json={"name": "x"}).status_code in (401, 403)
        assert client.delete(f"/institute/batches/{mine}", headers=h).status_code in (401, 403)
    assert client.patch(f"/institute/batches/{mine}", json={"name": "x"}).status_code in (401, 403)
    db = SessionLocal()
    assert db.query(Batch).filter(Batch.id == theirs).first().name == "Theirs"
    assert db.query(Batch).filter(Batch.id == mine).first().name == "Mine"
    db.close()


def test_institute_admin_deletes_batch_and_unassigns_everything_that_pointed_at_it():
    iid, ih = mk_institute(trial=True)
    a = _batch(institute_id=iid, name="Gone")
    keep = _batch(institute_id=iid, name="Keep")
    tid, _th = mk_teacher(institute_id=iid)
    _assign(tid, a)
    sid, _ = mk_student(institute_id=iid, batch_id=a)
    keep_sid, _ = mk_student(institute_id=iid, batch_id=keep)
    test_id = _mk_test(batch_id=a, institute_id=iid, teacher_id=tid, questions=1)
    db = SessionLocal()
    db.add(Announcement(institute_id=iid, batch_id=a, title="only A", body="x"))
    db.add(Announcement(institute_id=iid, batch_id=None, title="everyone", body="x"))
    db.commit()
    db.close()

    r = client.delete(f"/institute/batches/{a}", headers=ih)
    assert r.status_code == 200, r.text

    db = SessionLocal()
    assert db.query(Batch).filter(Batch.id == a).count() == 0
    assert db.query(Batch).filter(Batch.id == keep).count() == 1
    assert db.query(Student).filter(Student.id == sid).first().batch_id is None   # student kept, unassigned
    assert db.query(Student).filter(Student.id == keep_sid).first().batch_id == keep
    assert db.query(Test).filter(Test.id == test_id).first().batch_id is None     # test kept, unassigned
    assert db.query(TeacherBatchAssignment).filter(TeacherBatchAssignment.batch_id == a).count() == 0
    titles = {x.title for x in db.query(Announcement).filter(Announcement.institute_id == iid).all()}
    assert titles == {"everyone"}                                                  # batch-only notice removed
    db.close()


def test_institute_batch_delete_is_blocked_while_classes_use_it():
    iid, ih = mk_institute(trial=True)
    a = _batch(institute_id=iid, name="HasClasses")
    tid, _th = mk_teacher(institute_id=iid)
    db = SessionLocal()
    db.add(ClassSession(institute_id=iid, teacher_id=tid, batch_id=a, subject="Math",
                        start_time=datetime.utcnow(), end_time=datetime.utcnow()))
    db.commit()
    db.close()
    r = client.delete(f"/institute/batches/{a}", headers=ih)
    assert r.status_code == 409
    assert "1 class" in r.json()["detail"]
    db = SessionLocal()
    assert db.query(Batch).filter(Batch.id == a).count() == 1
    db.close()


# ======================= test delete =======================
def test_freelancer_deletes_own_test_without_attempts():
    tid, th = mk_teacher()
    t = _mk_test(teacher_id=tid, questions=3)
    assert _counts(t) == dict(test=1, questions=3, attempts=0)
    r = client.delete(f"/tests/{t}", headers=th)
    assert r.status_code == 200, r.text
    assert _counts(t) == dict(test=0, questions=0, attempts=0)
    assert client.delete(f"/tests/{t}", headers=th).status_code == 404  # already gone


def test_test_with_submitted_attempts_needs_force_and_reports_the_count():
    tid, th = mk_teacher()
    t = _mk_test(teacher_id=tid, questions=2, attempts=2)

    r = client.delete(f"/tests/{t}", headers=th)
    assert r.status_code == 409
    assert "2" in r.json()["detail"]
    assert _counts(t) == dict(test=1, questions=2, attempts=2)  # nothing removed

    r = client.delete(f"/tests/{t}?force=true", headers=th)
    assert r.status_code == 200, r.text
    assert _counts(t) == dict(test=0, questions=0, attempts=0)


def test_cannot_delete_another_teachers_or_institutes_test():
    tid, th = mk_teacher()
    other_tid, _oth = mk_teacher()
    iid, _ih = mk_institute(trial=True)
    theirs = _mk_test(teacher_id=other_tid)
    inst_test = _mk_test(institute_id=iid)
    for t in (theirs, inst_test):
        assert client.delete(f"/tests/{t}", headers=th).status_code == 404
        assert client.delete(f"/tests/{t}?force=true", headers=th).status_code == 404
        assert _counts(t)["test"] == 1


def test_institute_teacher_deletes_tests_only_in_assigned_batches():
    iid, _ih = mk_institute(trial=True)
    a, b = _batch(institute_id=iid, name="A"), _batch(institute_id=iid, name="B")
    ta, tha = mk_teacher(institute_id=iid)
    _assign(ta, a)
    mine = _mk_test(batch_id=a, institute_id=iid, teacher_id=ta)
    other_batch = _mk_test(batch_id=b, institute_id=iid)
    batchless = _mk_test(batch_id=None, institute_id=iid)

    assert client.delete(f"/tests/{mine}", headers=tha).status_code == 200
    assert _counts(mine)["test"] == 0
    for t in (other_batch, batchless):  # not their batch / admin-only: invisible, so 404
        assert client.delete(f"/tests/{t}", headers=tha).status_code == 404
        assert _counts(t)["test"] == 1


def test_student_cannot_delete_a_test():
    tid, _th = mk_teacher()
    sid, sh = mk_student(teacher_id=tid)
    t = _mk_test(teacher_id=tid)
    assert client.delete(f"/tests/{t}", headers=sh).status_code in (401, 403)
    assert client.delete(f"/tests/{t}").status_code in (401, 403)
    assert _counts(t)["test"] == 1
