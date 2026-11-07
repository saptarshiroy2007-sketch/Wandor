"""Push notifications: device registration, token routing, FCM send (mocked), class-notice hook."""
import types

from tests.test_billing_flow import (  # noqa: F401  (import sets the throwaway DB env)
    app, client, SessionLocal, mk_teacher, mk_institute, mk_student, _phone,
)
from app.auth import create_access_token
from app.models import Batch, DeviceToken
from app.routers import classes
from app.services import push

TOK = "fcm-token-" + "x" * 30


def _tok(n):
    return f"{TOK}-{n}"


def _rows():
    db = SessionLocal()
    try:
        return {(r.token): (r.role, r.subject_id) for r in db.query(DeviceToken).all()}
    finally:
        db.close()


def test_register_for_each_role_and_move_between_people():
    tid, th = mk_teacher()
    iid, ih = mk_institute()
    sid, sh = mk_student(teacher_id=tid)
    ph = {"Authorization": f"Bearer {create_access_token(sid, 'parent')}"}

    for n, (h, role, sub) in enumerate([(th, "teacher", tid), (ih, "institute_admin", iid),
                                        (sh, "student", sid), (ph, "parent", sid)]):
        r = client.post("/devices/register", headers=h, json={"token": _tok(f"r{n}"), "platform": "android"})
        assert r.status_code == 204, r.text
        assert _rows()[_tok(f"r{n}")] == (role, sub)

    # same handset, signed in as someone else -> token moves, no duplicate row
    r = client.post("/devices/register", headers=sh, json={"token": _tok("r0")})
    assert r.status_code == 204
    assert _rows()[_tok("r0")] == ("student", sid)


def test_register_requires_login_and_rejects_admin_and_junk():
    assert client.post("/devices/register", json={"token": _tok("a")}).status_code == 401
    admin = {"Authorization": f"Bearer {create_access_token('00000000-0000-0000-0000-000000000001', 'platform_admin')}"}
    assert client.post("/devices/register", headers=admin, json={"token": _tok("a")}).status_code == 403
    tid, th = mk_teacher()
    assert client.post("/devices/register", headers=th, json={"token": "short"}).status_code == 422


def test_unregister_only_removes_own_token():
    t1, h1 = mk_teacher()
    t2, h2 = mk_teacher()
    client.post("/devices/register", headers=h1, json={"token": _tok("u1")})
    assert client.post("/devices/unregister", headers=h2, json={"token": _tok("u1")}).status_code == 204
    assert _tok("u1") in _rows()                       # someone else's logout did nothing
    assert client.post("/devices/unregister", headers=h1, json={"token": _tok("u1")}).status_code == 204
    assert _tok("u1") not in _rows()


class _Fake:
    """Stands in for firebase_admin.messaging."""
    class UnregisteredError(Exception): ...
    class SenderIdMismatchError(Exception): ...
    MulticastMessage = staticmethod(lambda **kw: types.SimpleNamespace(**kw))
    Notification = staticmethod(lambda **kw: kw)
    AndroidConfig = staticmethod(lambda **kw: kw)

    def __init__(self, dead=()):
        self.dead, self.calls = set(dead), []

    def send_each_for_multicast(self, msg):
        self.calls.append(msg)
        resp = [types.SimpleNamespace(success=t not in self.dead,
                                      exception=self.UnregisteredError() if t in self.dead else None)
                for t in msg.tokens]
        return types.SimpleNamespace(success_count=sum(r.success for r in resp), responses=resp)


def test_send_is_noop_when_disabled(monkeypatch):
    monkeypatch.setattr(push.settings, "firebase_credentials_file", "")
    db = SessionLocal()
    assert push.send_to_tokens(db, ["t"], "Wandor", "hi") == 0
    db.close()


def test_send_routes_to_student_and_parent_and_prunes_dead_tokens(monkeypatch):
    tid, th = mk_teacher()
    sid, sh = mk_student(teacher_id=tid)
    other, oh = mk_student(teacher_id=tid)
    ph = {"Authorization": f"Bearer {create_access_token(sid, 'parent')}"}
    client.post("/devices/register", headers=sh, json={"token": _tok("s")})
    client.post("/devices/register", headers=ph, json={"token": _tok("p")})
    client.post("/devices/register", headers=oh, json={"token": _tok("o")})  # a different student

    fake = _Fake(dead={_tok("p")})
    monkeypatch.setattr(push.settings, "firebase_credentials_file", "x.json")
    monkeypatch.setattr(push, "_messaging", lambda: fake)

    db = SessionLocal()
    n = push.push_to_students(db, [sid], "Wandor", "Class CANCELLED", {"type": "class_cancelled"})
    db.close()
    assert n == 1
    assert set(fake.calls[0].tokens) == {_tok("s"), _tok("p")}      # not the other student's phone
    assert fake.calls[0].data == {"type": "class_cancelled"}
    rows = _rows()
    assert _tok("p") not in rows and _tok("s") in rows and _tok("o") in rows   # dead one pruned


def test_class_notice_also_pushes_to_the_batch(monkeypatch):
    tid, th = mk_teacher()
    db = SessionLocal()
    b = Batch(name="Push batch", teacher_id=tid)
    db.add(b)
    db.commit()
    bid = b.id
    db.close()
    sid, _ = mk_student(teacher_id=tid, batch_id=bid)

    seen = {}
    monkeypatch.setattr(classes, "notify", lambda *a, **k: "whatsapp")
    monkeypatch.setattr(classes, "push_to_students",
                        lambda db, ids, title, body, data=None: seen.update(ids=list(ids), body=body, data=data))
    db = SessionLocal()
    classes._notify_batch(db, None, tid, bid, "Class CANCELLED: Maths", "class_cancelled")
    db.close()
    assert seen == {"ids": [sid], "body": "Class CANCELLED: Maths", "data": {"type": "class_cancelled"}}
