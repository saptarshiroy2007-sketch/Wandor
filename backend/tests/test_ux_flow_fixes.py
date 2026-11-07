"""UX / user-flow fixes: country code on sends, honest OTP responses, staff-login lockout.

Run from backend/:   python -m pytest tests/test_ux_flow_fixes.py -q
"""
import pytest

from tests.test_billing_flow import (  # noqa: F401  (import sets env + creates schema)
    client, SessionLocal, mk_teacher, mk_institute, _phone, _limits,
)
from app.database import settings
from app.models import AuthLockout, Institute, OtpCode, Teacher
from app.routers import auth as auth_router
from app.services import notify as notify_mod


@pytest.fixture(autouse=True)
def _clean():
    db = SessionLocal()
    db.query(AuthLockout).delete()
    db.query(OtpCode).delete()
    db.commit()
    db.close()
    with _limits(rate_limit_login_per_min=1000, rate_limit_otp_per_min=1000):
        yield


@pytest.fixture
def sent(monkeypatch):
    out = []
    monkeypatch.setattr(auth_router, "notify", lambda phone, msg, kind=None, params=None: (out.append((phone, kind)) or "whatsapp"))
    return out


def _teacher_phone(tid):
    db = SessionLocal()
    p = db.query(Teacher).get(tid).phone
    db.close()
    return p


def _institute_phone(iid):
    db = SessionLocal()
    p = db.query(Institute).get(iid).owner_phone
    db.close()
    return p


# ---------------- country code ----------------
def test_bare_ten_digit_phone_gets_the_country_code():
    assert notify_mod.international_digits("9876543210") == "919876543210"
    assert notify_mod.sms_number("9876543210") == "+919876543210"


def test_other_lengths_are_left_alone_and_default_is_configurable(monkeypatch):
    assert notify_mod.international_digits("447911123456") == "447911123456"
    assert notify_mod.international_digits("+91 98765-43210") == "919876543210"   # 12 digits already
    monkeypatch.setattr(settings, "default_country_code", "44")
    assert notify_mod.international_digits("7911123456") == "447911123456"


def test_whatsapp_and_sms_payloads_use_the_international_number(monkeypatch):
    posted = {}

    class R:
        status_code = 200

    monkeypatch.setattr(notify_mod.httpx, "post", lambda url, json=None, headers=None, timeout=None: (posted.update(json) or R()))
    assert notify_mod.send_whatsapp("9876543210", "hi") is True
    assert posted["to"] == "919876543210"
    posted.clear()
    assert notify_mod.send_whatsapp("9876543210", "hi", "some_template", ["x"]) is True
    assert posted["to"] == "919876543210"

    calls = {}

    class FakeTwilio:
        def __init__(self, *a, **k):
            self.messages = self

        def create(self, **kw):
            calls.update(kw)

    monkeypatch.setattr(notify_mod, "TwilioClient", FakeTwilio)
    assert notify_mod.send_sms("9876543210", "hi") is True
    assert calls["to"] == "+919876543210"


# ---------------- honest OTP responses ----------------
def _signup(phone):
    return client.post("/auth/teacher-signup", json={"name": "Asha", "phone": phone, "password": "secret123"})


def test_first_signup_says_sent_and_a_quick_repeat_says_why_not(sent):
    p = _phone()
    r = _signup(p)
    assert r.status_code == 200 and r.json()["sent"] is True
    r = _signup(p)
    assert r.status_code == 200 and r.json()["sent"] is False
    assert "wait a minute" in r.json()["message"].lower()
    assert len(sent) == 1


def test_hourly_cap_is_reported_on_signup(sent, monkeypatch):
    monkeypatch.setattr(settings, "otp_max_per_phone_per_hour", 1)
    p = _phone()
    monkeypatch.setattr(auth_router, "OTP_REQUEST_COOLDOWN_SECONDS", 0)
    assert _signup(p).json()["sent"] is True
    r = _signup(p)
    assert r.json()["sent"] is False and "hour" in r.json()["message"]


def test_non_indian_numbers_get_a_clear_400_on_every_otp_endpoint(sent):
    r = _signup("447911123456")
    assert r.status_code == 400 and "Indian mobile" in r.json()["detail"]
    r = client.post("/auth/institute-signup", json={"name": "I", "owner_phone": "447911123456", "password": "secret123"})
    assert r.status_code == 400
    r = client.post("/auth/password-reset/request", json={"role": "teacher", "phone": "447911123456"})
    assert r.status_code == 400
    assert sent == []
    db = SessionLocal()
    assert db.query(Teacher).filter(Teacher.phone == "447911123456").first() is None   # no junk row
    db.close()


def test_password_reset_stays_generic_for_unknown_and_known_numbers(sent):
    tid, _ = mk_teacher()
    known = client.post("/auth/password-reset/request", json={"role": "teacher", "phone": _teacher_phone(tid)})
    unknown = client.post("/auth/password-reset/request", json={"role": "teacher", "phone": _phone()})
    assert known.status_code == unknown.status_code == 200
    assert known.json() == unknown.json()                       # nothing reveals which numbers have accounts
    again = client.post("/auth/password-reset/request", json={"role": "teacher", "phone": _teacher_phone(tid)})
    assert again.json() == known.json()                         # cooldown is not revealed either
    assert len(sent) == 1


def test_unverified_login_only_claims_a_code_was_sent_when_one_was(sent):
    p = _phone()
    assert _signup(p).json()["sent"] is True                    # signup sent a code, 60s cooldown now running
    r = client.post("/auth/login", json={"phone": p, "password": "secret123"})
    assert r.status_code == 403
    assert "sent a new code" not in r.json()["detail"]
    assert "already have a code" in r.json()["detail"]


# ---------------- staff login lockout ----------------
def test_teacher_login_locks_after_five_wrong_passwords_and_points_to_forgot_password():
    tid, _ = mk_teacher()
    p = _teacher_phone(tid)
    for _ in range(5):
        assert client.post("/auth/login", json={"phone": p, "password": "nope"}).status_code == 401
    r = client.post("/auth/login", json={"phone": p, "password": "pw"})          # even the right one
    assert r.status_code == 429 and "Forgot password" in r.json()["detail"]
    assert int(r.headers["Retry-After"]) >= 1


def test_a_right_password_clears_the_teacher_count():
    tid, _ = mk_teacher()
    p = _teacher_phone(tid)
    for _ in range(4):
        client.post("/auth/login", json={"phone": p, "password": "nope"})
    assert client.post("/auth/login", json={"phone": p, "password": "pw"}).status_code == 200
    for _ in range(4):
        client.post("/auth/login", json={"phone": p, "password": "nope"})
    assert client.post("/auth/login", json={"phone": p, "password": "pw"}).status_code == 200


def test_institute_login_locks_too_and_unknown_phones_behave_the_same():
    iid, _ = mk_institute()
    p = _institute_phone(iid)
    for _ in range(5):
        assert client.post("/auth/institute-login", json={"phone": p, "password": "nope"}).status_code == 401
    assert client.post("/auth/institute-login", json={"phone": p, "password": "pw"}).status_code == 429
    ghost = _phone()
    for _ in range(5):
        assert client.post("/auth/institute-login", json={"phone": ghost, "password": "x"}).status_code == 401
    assert client.post("/auth/institute-login", json={"phone": ghost, "password": "x"}).status_code == 429


def test_teacher_and_institute_locks_are_separate():
    tid, _ = mk_teacher()
    p = _teacher_phone(tid)
    for _ in range(5):
        client.post("/auth/login", json={"phone": p, "password": "nope"})
    assert client.post("/auth/institute-login", json={"phone": p, "password": "x"}).status_code == 401


def test_password_reset_otp_lifts_a_teacher_lock(sent, monkeypatch):
    tid, _ = mk_teacher()
    p = _teacher_phone(tid)
    for _ in range(5):
        client.post("/auth/login", json={"phone": p, "password": "nope"})
    assert client.post("/auth/login", json={"phone": p, "password": "pw"}).status_code == 429
    monkeypatch.setattr(auth_router.secrets, "randbelow", lambda n: 123456 if n == 1_000_000 else 1)
    assert client.post("/auth/password-reset/request", json={"role": "teacher", "phone": p}).status_code == 200
    r = client.post("/auth/password-reset/confirm", json={"role": "teacher", "phone": p, "code": "123456", "new_password": "newpass99"})
    assert r.status_code == 200
    assert client.post("/auth/login", json={"phone": p, "password": "newpass99"}).status_code == 200


def test_parent_and_student_lock_messages_name_the_right_next_step():
    from app.services import lockout
    assert "child's teacher" in lockout._locked_error(__import__("datetime").datetime.utcnow(), lockout.PARENT_PIN).detail
    assert "your teacher" in lockout._locked_error(__import__("datetime").datetime.utcnow(), lockout.STUDENT_LOGIN).detail
