"""Roles plan step 3: institute-admin oversight (per-teacher activity + an admin parent inbox).

Run from backend/:   python -m pytest tests/test_roles_oversight.py -q
"""
from datetime import timedelta

from tests.test_billing_flow import (  # noqa: F401  (import sets env + creates schema)
    client, mk_teacher, mk_institute, mk_student, SessionLocal,
)
from app.models import (
    AttendanceRecord, Batch, ClassSession, ClassStatus, ParentRequest, TeacherBatchAssignment,
    Test, TestType,
)
from app.timeutil import utcnow


def _mk(model, **kw):
    db = SessionLocal()
    row = model(**kw)
    db.add(row)
    db.commit()
    rid = row.id
    db.close()
    return rid


def _cls(iid, bid, tid, start_h, status=ClassStatus.scheduled, subject="Maths"):
    start = utcnow() + timedelta(hours=start_h)
    return _mk(ClassSession, institute_id=iid, batch_id=bid, teacher_id=tid, subject=subject,
               status=status, start_time=start, end_time=start + timedelta(hours=1))


def _world():
    iid, ih = mk_institute(trial=True)
    a, b, c = (_mk(Batch, institute_id=iid, name=n) for n in ("A", "B", "C"))
    ta, tha = mk_teacher(institute_id=iid)
    tb, thb = mk_teacher(institute_id=iid)
    for t, bt in ((ta, a), (tb, b)):
        _mk(TeacherBatchAssignment, teacher_id=t, batch_id=bt)
    sa, _ = mk_student(institute_id=iid, batch_id=a)
    sa2, _ = mk_student(institute_id=iid, batch_id=a)
    sb, _ = mk_student(institute_id=iid, batch_id=b)
    sc, _ = mk_student(institute_id=iid, batch_id=c)  # batch C has NO teacher
    return dict(iid=iid, ih=ih, a=a, b=b, c=c, ta=ta, tha=tha, tb=tb, thb=thb, sa=sa, sa2=sa2, sb=sb, sc=sc)


def _by_id(rows):
    return {r["id"]: r for r in rows}


# ------------------------------- per-teacher activity -------------------------------
def test_activity_requires_institute_admin():
    w = _world()
    assert client.get("/institute/teachers/activity", headers=w["tha"]).status_code in (401, 403)
    assert client.get("/institute/teachers/activity").status_code == 401


def test_activity_counts_are_per_teacher_and_exclude_other_institutes():
    w = _world()
    iid, a = w["iid"], w["a"]
    done_marked = _cls(iid, a, w["ta"], -5)                        # taught + attendance marked
    _cls(iid, a, w["ta"], -4)                                      # taught, attendance NOT marked
    _cls(iid, a, w["ta"], -3, status=ClassStatus.cancelled)        # cancelled
    _cls(iid, a, w["ta"], +6)                                      # still upcoming
    _cls(iid, a, w["ta"], -24 * 60)                                # outside the 30-day window
    db = SessionLocal()
    for sid in (w["sa"], w["sa2"]):
        db.add(AttendanceRecord(institute_id=iid, class_session_id=done_marked, student_id=sid,
                                present=True, marked_by_teacher_id=w["ta"], marked_at=utcnow()))
    db.add(Test(institute_id=iid, teacher_id=w["ta"], title="T1", test_type=TestType.mcq_auto,
                duration_minutes=5, batch_id=a))
    db.add(ParentRequest(institute_id=iid, student_id=w["sa"], kind="message", body="hi",
                         status="resolved", reply="ok", replied_at=utcnow(), replied_by_teacher_id=w["ta"]))
    db.commit()
    db.close()
    # a second institute with its own busy teacher must never appear
    other, _ = mk_institute(trial=True)
    ob = _mk(Batch, institute_id=other, name="X")
    ot, _ = mk_teacher(institute_id=other)
    _cls(other, ob, ot, -2)

    r = client.get("/institute/teachers/activity", headers=w["ih"])
    assert r.status_code == 200, r.text
    rows = _by_id(r.json()["teachers"])
    assert set(rows) == {w["ta"], w["tb"]}                         # never the other institute's teacher
    ta = rows[w["ta"]]
    assert ta["classes_taught"] == 2 and ta["classes_cancelled"] == 1 and ta["classes_upcoming"] == 1
    assert ta["classes_unmarked"] == 1
    assert ta["attendance_sessions_marked"] == 1 and ta["attendance_marks"] == 2
    assert ta["tests_created"] == 1 and ta["parent_replies"] == 1
    assert [x["name"] for x in ta["batches"]] == ["A"]
    assert "last_active_at" not in ta                              # removed on purpose (owner decision)
    tb = rows[w["tb"]]
    assert all(tb[k] == 0 for k in ("classes_taught", "classes_cancelled", "classes_upcoming", "classes_unmarked",
                                    "attendance_marks", "tests_created", "parent_replies"))


def test_activity_window_changes_the_numbers_and_is_validated():
    w = _world()
    _cls(w["iid"], w["a"], w["ta"], -24 * 10)                      # 10 days ago
    in30 = _by_id(client.get("/institute/teachers/activity?days=30", headers=w["ih"]).json()["teachers"])
    in7 = _by_id(client.get("/institute/teachers/activity?days=7", headers=w["ih"]).json()["teachers"])
    assert in30[w["ta"]]["classes_taught"] == 1 and in7[w["ta"]]["classes_taught"] == 0
    assert client.get("/institute/teachers/activity?days=0", headers=w["ih"]).status_code == 422
    assert client.get("/institute/teachers/activity?days=999", headers=w["ih"]).status_code == 422


def test_activity_ignores_classes_by_teachers_of_other_institutes_in_same_batch_ids():
    w = _world()
    # a class row carrying this institute's batch but another institute's id must not be counted
    other, _ = mk_institute(trial=True)
    _cls(other, w["a"], w["ta"], -3)
    row = _by_id(client.get("/institute/teachers/activity", headers=w["ih"]).json()["teachers"])[w["ta"]]
    assert row["classes_taught"] == 0


# ------------------------------- admin parent inbox -------------------------------
def _req(iid, sid, body="hello", status="new", kind="message"):
    return _mk(ParentRequest, institute_id=iid, student_id=sid, kind=kind, body=body, status=status)


def test_admin_inbox_sees_every_batch_with_teachers_and_flags_unstaffed_batches():
    w = _world()
    ra, rb, rc = _req(w["iid"], w["sa"]), _req(w["iid"], w["sb"]), _req(w["iid"], w["sc"])
    other, _ = mk_institute(trial=True)
    os_, _ = mk_student(institute_id=other)
    ro = _req(other, os_)
    r = client.get("/institute/parent-requests", headers=w["ih"])
    assert r.status_code == 200, r.text
    assert r.json()["total"] == 3
    rows = _by_id(r.json()["items"])
    assert set(rows) == {ra, rb, rc} and ro not in rows            # all batches, never another institute
    assert rows[ra]["batch_teachers"] == [client.get("/auth/me", headers=w["tha"]).json()["name"]]
    assert rows[ra]["unassigned"] is False
    assert rows[rc]["batch_teachers"] == [] and rows[rc]["unassigned"] is True   # nobody teaches batch C
    # per-teacher inbox is unchanged: ta still only sees batch A
    mine = [x["id"] for x in client.get("/parent-requests", headers=w["tha"]).json()]
    assert mine == [ra]


def test_admin_inbox_status_filter_and_role_guard():
    w = _world()
    _req(w["iid"], w["sa"], status="new")
    done = _req(w["iid"], w["sb"], status="resolved")
    assert [x["id"] for x in client.get("/institute/parent-requests?status=resolved", headers=w["ih"]).json()["items"]] == [done]
    assert client.get("/institute/parent-requests?status=open", headers=w["ih"]).json()["total"] == 1
    assert client.get("/institute/parent-requests?status=bogus", headers=w["ih"]).status_code == 422
    assert client.get("/institute/parent-requests", headers=w["tha"]).status_code in (401, 403)


def test_admin_can_reply_and_resolve_but_only_inside_own_institute():
    w = _world()
    rc = _req(w["iid"], w["sc"])
    r = client.patch(f"/institute/parent-requests/{rc}", headers=w["ih"], json={"reply": "We will call you."})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "resolved" and body["reply"] == "We will call you."
    assert body["replied_by"] is None                             # admin replies carry no name (owner decision)
    # a status-only change works, an empty body does not
    assert client.patch(f"/institute/parent-requests/{rc}", headers=w["ih"], json={"status": "seen"}).json()["status"] == "seen"
    assert client.patch(f"/institute/parent-requests/{rc}", headers=w["ih"], json={}).status_code == 400
    # another institute's admin cannot touch it (404, not 403: existence does not leak)
    _, other_h = mk_institute(trial=True)
    assert client.patch(f"/institute/parent-requests/{rc}", headers=other_h, json={"reply": "x"}).status_code == 404


def test_replied_by_names_the_teacher_when_a_teacher_answered():
    w = _world()
    rid = _req(w["iid"], w["sa"])
    client.patch(f"/parent-requests/{rid}", headers=w["tha"], json={"reply": "Sure"})
    row = _by_id(client.get("/institute/parent-requests", headers=w["ih"]).json()["items"])[rid]
    assert row["replied_by"] == client.get("/auth/me", headers=w["tha"]).json()["name"]


def test_admin_inbox_is_paged():
    w = _world()
    ids = [_req(w["iid"], w["sa"], body=f"m{i}") for i in range(5)]
    r1 = client.get("/institute/parent-requests?limit=2&offset=0", headers=w["ih"]).json()
    r2 = client.get("/institute/parent-requests?limit=2&offset=2", headers=w["ih"]).json()
    r3 = client.get("/institute/parent-requests?limit=2&offset=4", headers=w["ih"]).json()
    assert r1["total"] == r2["total"] == r3["total"] == 5
    assert (len(r1["items"]), len(r2["items"]), len(r3["items"])) == (2, 2, 1)
    seen = [x["id"] for r in (r1, r2, r3) for x in r["items"]]
    assert sorted(seen) == sorted(ids) and len(set(seen)) == 5     # no overlap, nothing missing
    assert client.get("/institute/parent-requests?limit=0", headers=w["ih"]).status_code == 422
    assert client.get("/institute/parent-requests?limit=101", headers=w["ih"]).status_code == 422
    assert client.get("/institute/parent-requests?offset=-1", headers=w["ih"]).status_code == 422
    # total follows the status filter
    client.patch(f"/institute/parent-requests/{ids[0]}", headers=w["ih"], json={"status": "resolved"})
    assert client.get("/institute/parent-requests?status=open&limit=2", headers=w["ih"]).json()["total"] == 4
