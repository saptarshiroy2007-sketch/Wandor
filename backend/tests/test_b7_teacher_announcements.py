"""Gap audit B7: an institute teacher's announcements list includes the admin's notices (institute-wide
and for their assigned batches), marks them as from the admin, and cannot delete them.

Run from backend/:   python -m pytest tests/test_b7_teacher_announcements.py -q
"""
from tests.test_billing_flow import (  # noqa: F401  (import sets env + creates schema)
    client, mk_teacher, mk_institute, SessionLocal,
)
from app.models import Announcement, Batch, TeacherBatchAssignment


def _mk(model, **kw):
    db = SessionLocal()
    row = model(**kw)
    db.add(row)
    db.commit()
    rid = row.id
    db.close()
    return rid


def _titles(headers):
    r = client.get("/announcements", headers=headers)
    assert r.status_code == 200, r.text
    return {a["title"]: a for a in r.json()}


def _world():
    iid, ih = mk_institute(trial=True)
    a = _mk(Batch, institute_id=iid, name="A")
    b = _mk(Batch, institute_id=iid, name="B")
    ta, tha = mk_teacher(institute_id=iid)
    _mk(TeacherBatchAssignment, teacher_id=ta, batch_id=a)
    _mk(Announcement, institute_id=iid, teacher_id=None, batch_id=None, title="admin-all", body="x")
    _mk(Announcement, institute_id=iid, teacher_id=None, batch_id=a, title="admin-A", body="x")
    _mk(Announcement, institute_id=iid, teacher_id=None, batch_id=b, title="admin-B", body="x")
    _mk(Announcement, institute_id=iid, teacher_id=ta, batch_id=a, title="mine-A", body="x")
    other_iid, _oh = mk_institute(trial=True)
    _mk(Announcement, institute_id=other_iid, teacher_id=None, batch_id=None, title="other-institute", body="x")
    return dict(iid=iid, ih=ih, a=a, b=b, ta=ta, tha=tha)


def test_institute_teacher_sees_admin_all_admin_assigned_batch_and_own_but_not_other_batches_or_institutes():
    w = _world()
    got = _titles(w["tha"])
    assert set(got) == {"admin-all", "admin-A", "mine-A"}


def test_from_admin_flag_distinguishes_admin_notices_from_the_teachers_own():
    w = _world()
    got = _titles(w["tha"])
    assert got["admin-all"]["from_admin"] is True and got["admin-A"]["from_admin"] is True
    assert got["mine-A"]["from_admin"] is False


def test_institute_teacher_with_no_assigned_batches_still_sees_institute_wide_notices_only():
    iid, _ih = mk_institute(trial=True)
    b = _mk(Batch, institute_id=iid, name="B")
    _t, th = mk_teacher(institute_id=iid)
    _mk(Announcement, institute_id=iid, teacher_id=None, batch_id=None, title="all", body="x")
    _mk(Announcement, institute_id=iid, teacher_id=None, batch_id=b, title="batch", body="x")
    assert set(_titles(th)) == {"all"}


def test_freelancer_list_is_unchanged_and_never_shows_another_freelancers_notices():
    t1, h1 = mk_teacher()
    t2, h2 = mk_teacher()
    _mk(Announcement, teacher_id=t1, title="t1-notice", body="x")
    _mk(Announcement, teacher_id=t2, title="t2-notice", body="x")
    got = _titles(h1)
    assert set(got) == {"t1-notice"} and got["t1-notice"]["from_admin"] is False


def test_institute_teacher_cannot_delete_an_admin_notice_but_can_delete_their_own():
    w = _world()
    db = SessionLocal()
    ids = {a.title: a.id for a in db.query(Announcement).filter(Announcement.institute_id == w["iid"]).all()}
    db.close()
    assert client.delete(f"/announcements/{ids['admin-A']}", headers=w["tha"]).status_code == 404
    assert client.delete(f"/announcements/{ids['admin-all']}", headers=w["tha"]).status_code == 404
    db = SessionLocal()
    assert db.query(Announcement).filter(Announcement.id.in_([ids["admin-A"], ids["admin-all"]])).count() == 2
    db.close()
    assert client.delete(f"/announcements/{ids['mine-A']}", headers=w["tha"]).status_code == 200
    # the admin can still delete their own notice
    assert client.delete(f"/institute/announcements/{ids['admin-A']}", headers=w["ih"]).status_code == 200


def test_freelancer_deletes_own_notice_only():
    t1, h1 = mk_teacher()
    t2, _h2 = mk_teacher()
    mine = _mk(Announcement, teacher_id=t1, title="m", body="x")
    theirs = _mk(Announcement, teacher_id=t2, title="t", body="x")
    assert client.delete(f"/announcements/{theirs}", headers=h1).status_code == 404
    assert client.delete(f"/announcements/{mine}", headers=h1).status_code == 200
