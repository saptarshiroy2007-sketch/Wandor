"""Security hardening: private uploads, per-account PIN lockout, OTP send-cost caps.

Run from backend/:   python -m pytest tests/test_security_hardening.py -q
Reuses the throwaway-DB bootstrap from test_billing_flow.
"""
import re
import time
from datetime import datetime, timedelta

import pytest

from tests.test_billing_flow import (  # noqa: F401  (import sets env + creates schema)
    client, SessionLocal, mk_teacher, mk_institute, mk_student, _phone, _limits,
)
from app.auth import hash_password
from app.database import settings
from app.models import AuthLockout, OtpCode, Student, Test, Teacher
from app.routers import auth as auth_router
from app.services import lockout, storage

PDF = b"%PDF-1.4\n%fake test paper\n"
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 64


@pytest.fixture(autouse=True)
def _clean(tmp_path, monkeypatch):
    """Every test: own upload dir, no rate-limit noise from other tests, caps back to defaults."""
    monkeypatch.setattr(storage, "UPLOAD_DIR", tmp_path)
    monkeypatch.setattr(settings, "storage_backend", "local")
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
    monkeypatch.setattr(auth_router, "notify", lambda phone, msg, kind=None, params=None: (out.append((phone, kind, msg)) or "whatsapp"))
    return out


# ============================ uploads ============================
def _upload_doc(h, data=PDF):
    r = client.post("/uploads/test-document", headers=h, files={"file": ("paper.pdf", data, "application/pdf")})
    assert r.status_code == 200, r.text
    return r.json()


def test_upload_returns_stored_reference_and_a_signed_link():
    _, h = mk_teacher(trial=True)
    j = _upload_doc(h)
    assert re.fullmatch(r"/uploads/[0-9a-f-]{36}\.pdf", j["url"])          # what gets stored in the DB
    assert j["signed_url"].startswith(j["url"] + "?exp=") and "&sig=" in j["signed_url"]


def test_unsigned_upload_url_is_not_publicly_readable():
    _, h = mk_teacher(trial=True)
    j = _upload_doc(h)
    assert client.get(j["url"]).status_code in (401, 403, 404)            # no signature
    assert client.get(j["signed_url"]).status_code == 200                  # with the signature
    assert client.get(j["signed_url"]).content == PDF


def test_signed_link_rejects_expired_tampered_and_traversal():
    _, h = mk_teacher(trial=True)
    j = _upload_doc(h)
    name = j["url"].split("/")[-1]
    # expired
    exp = int(time.time()) - 5
    old = f"/uploads/{name}?exp={exp}&sig={storage._sig(name, exp)}"
    assert client.get(old).status_code == 403
    # signature for another file does not open this one
    other = _upload_doc(h)["url"].split("/")[-1]
    exp = int(time.time()) + 600
    assert client.get(f"/uploads/{name}?exp={exp}&sig={storage._sig(other, exp)}").status_code == 403
    # extended expiry with the old signature
    q = j["signed_url"]
    assert client.get(re.sub(r"exp=\d+", f"exp={int(time.time()) + 10**7}", q)).status_code == 403
    # path traversal never reaches the disk
    assert client.get("/uploads/..%2f..%2fetc%2fpasswd").status_code in (403, 404)
    assert client.get("/uploads/not-a-uuid.pdf?exp=9999999999&sig=x").status_code in (403, 404)


def test_served_file_has_safe_headers():
    _, h = mk_teacher(trial=True)
    r = client.get(_upload_doc(h)["signed_url"])
    assert r.headers["content-type"] == "application/pdf"
    assert r.headers["x-content-type-options"] == "nosniff"
    assert "private" in r.headers["cache-control"]


def test_student_sees_signed_document_link_and_db_keeps_the_plain_reference():
    tid, th = mk_teacher(trial=True)
    sid, sh = mk_student(teacher_id=tid)
    up = _upload_doc(th)
    r = client.post("/tests/document", headers=th, json={"title": "Paper", "document_url": up["signed_url"]})
    assert r.status_code == 200, r.text   # a signed link pasted back is accepted...
    test_id = r.json()["test_id"]
    db = SessionLocal()
    assert db.query(Test).filter(Test.id == test_id).one().document_url == up["url"]  # ...and stored WITHOUT the signature
    db.close()
    att = client.post(f"/tests/{test_id}/start", headers=sh)
    assert att.status_code == 200, att.text
    doc = att.json()["document_url"]
    assert "sig=" in doc and client.get(doc).status_code == 200


def test_profile_photo_is_private_but_shown_to_its_owner():
    tid, th = mk_teacher(trial=True)
    r = client.post("/uploads/profile-photo/teacher", headers=th, files={"file": ("me.png", PNG, "image/png")})
    assert r.status_code == 200, r.text
    j = r.json()
    assert client.get(j["url"]).status_code in (401, 403, 404)
    me = client.get("/auth/me", headers=th).json()
    assert "sig=" in me["photo_url"] and client.get(me["photo_url"]).status_code == 200
    db = SessionLocal()
    assert db.query(Teacher).filter(Teacher.id == tid).one().photo_url == j["url"]   # DB: plain reference
    db.close()


def test_external_links_pass_through_untouched():
    assert storage.signed_url("https://example.com/a.pdf") == "https://example.com/a.pdf"
    assert storage.signed_url(None) is None


class _FakeS3:
    def __init__(self):
        self.puts, self.presigns = [], []

    def put_object(self, **kw):
        self.puts.append(kw)

    def generate_presigned_url(self, op, Params, ExpiresIn):
        self.presigns.append((op, Params, ExpiresIn))
        return f"https://s3.example/{Params['Bucket']}/{Params['Key']}?X-Amz-Expires={ExpiresIn}"


def test_s3_backend_stores_privately_and_hands_out_expiring_links(monkeypatch):
    import boto3
    fake = _FakeS3()
    monkeypatch.setattr(boto3, "client", lambda *a, **k: fake)
    monkeypatch.setattr(settings, "storage_backend", "s3")
    monkeypatch.setattr(settings, "s3_bucket", "wandor-private")
    stored = storage.save_file(PDF, "upload.pdf")
    assert re.fullmatch(r"/uploads/[0-9a-f-]{36}\.pdf", stored)               # never a public bucket URL
    put = fake.puts[0]
    assert put["Bucket"] == "wandor-private" and put["ContentType"] == "application/pdf"
    assert "ACL" not in put                                                    # nothing public-read
    url = storage.signed_url(stored)
    assert url.startswith("https://s3.example/wandor-private/") and "X-Amz-Expires=" in url
    assert fake.presigns[0][2] == settings.upload_url_ttl_seconds


# ============================ PIN lockout ============================
def _parent(pin="4321"):
    sid, _ = mk_student()
    db = SessionLocal()
    s = db.query(Student).filter(Student.id == sid).one()
    s.parent_pin_hash = hash_password(pin)
    phone = s.phone
    db.commit(); db.close()
    return sid, phone


def _plogin(phone, pin):
    return client.post("/auth/parent-login", json={"student_phone": phone, "pin": pin})


def test_parent_pin_locks_after_five_wrong_guesses_even_for_the_right_pin():
    _, phone = _parent()
    for _ in range(5):
        assert _plogin(phone, "0000").status_code == 401
    r = _plogin(phone, "4321")                                   # correct, but the account is locked
    assert r.status_code == 429, r.text
    assert int(r.headers["Retry-After"]) > 0 and "Try again" in r.json()["detail"]


def test_wrong_guesses_below_the_limit_do_not_lock_and_a_success_resets_the_count():
    _, phone = _parent()
    for _ in range(4):
        assert _plogin(phone, "0000").status_code == 401
    assert _plogin(phone, "4321").status_code == 200
    for _ in range(4):
        assert _plogin(phone, "0000").status_code == 401
    assert _plogin(phone, "4321").status_code == 200             # still not locked


def _lock_row(phone, scope="parent_pin"):
    db = SessionLocal()
    row = db.query(AuthLockout).filter(AuthLockout.scope == scope, AuthLockout.key == phone).one()
    out = (row.locked_until, row.lock_count)
    db.close()
    return out


def _expire_lock(phone, scope="parent_pin"):
    db = SessionLocal()
    row = db.query(AuthLockout).filter(AuthLockout.scope == scope, AuthLockout.key == phone).one()
    row.locked_until = datetime.utcnow() - timedelta(seconds=1)
    db.commit(); db.close()


def test_lockout_expires_on_its_own_and_each_repeat_lasts_longer():
    _, phone = _parent()
    for _ in range(5):
        _plogin(phone, "0000")
    until1, n1 = _lock_row(phone)
    assert timedelta(minutes=settings.pin_lockout_minutes - 1) < until1 - datetime.utcnow() <= timedelta(minutes=settings.pin_lockout_minutes, seconds=5)
    _expire_lock(phone)                                          # time passes: the lock is over...
    for _ in range(5):                                           # ...but the attacker keeps going
        assert _plogin(phone, "0000").status_code == 401
    until2, n2 = _lock_row(phone)
    assert n2 == n1 + 1 and until2 - datetime.utcnow() > timedelta(minutes=2 * settings.pin_lockout_minutes - 1)  # doubled
    _expire_lock(phone)
    assert _plogin(phone, "4321").status_code == 200             # the real parent gets in once it expires
    assert _plogin(phone, "0000").status_code == 401            # and a success wiped the slate
    db = SessionLocal()
    assert db.query(AuthLockout).filter(AuthLockout.key == phone).one().lock_count == 0
    db.close()


def test_lockout_is_per_phone_and_does_not_reveal_whether_the_phone_exists():
    _, phone = _parent()
    _, other = _parent()
    for _ in range(5):
        _plogin(phone, "0000")
    assert _plogin(other, "4321").status_code == 200             # neighbours unaffected
    ghost = "9111100000"
    for _ in range(5):
        assert _plogin(ghost, "0000").status_code == 401
    assert _plogin(ghost, "0000").status_code == 429             # same behaviour for a number with no account


def test_attempts_are_counted_before_the_pin_is_checked():
    """Parallel guesses must not all get through: the slot is reserved first."""
    for _ in range(settings.pin_max_failures):
        lockout_begin("parent_pin", "9222200001")
    with pytest.raises(Exception) as e:
        lockout_begin("parent_pin", "9222200001")                # 6th, no failure recorded in between
    assert getattr(e.value, "status_code", None) == 429


def lockout_begin(scope, key):
    db = SessionLocal()
    try:
        lockout.begin_attempt(db, scope, key)
    finally:
        db.close()


def test_teacher_or_admin_resetting_the_pin_clears_the_lock():
    tid, th = mk_teacher(trial=True)
    sid, _ = mk_student(teacher_id=tid)
    client.post(f"/students/{sid}/set-parent-pin", headers=th, json={"pin": "1357"})
    db = SessionLocal(); phone = db.query(Student).filter(Student.id == sid).one().phone; db.close()
    for _ in range(5):
        _plogin(phone, "0000")
    assert _plogin(phone, "1357").status_code == 429
    assert client.post(f"/students/{sid}/set-parent-pin", headers=th, json={"pin": "2468"}).status_code == 200
    assert _plogin(phone, "2468").status_code == 200

    iid, ih = mk_institute(trial=True)
    sid2, _ = mk_student(institute_id=iid)
    client.post(f"/institute/students/{sid2}/set-parent-pin", headers=ih, json={"pin": "1357"})
    db = SessionLocal(); phone2 = db.query(Student).filter(Student.id == sid2).one().phone; db.close()
    for _ in range(5):
        _plogin(phone2, "0000")
    assert _plogin(phone2, "1357").status_code == 429
    client.post(f"/institute/students/{sid2}/set-parent-pin", headers=ih, json={"pin": "2468"})
    assert _plogin(phone2, "2468").status_code == 200


def test_student_login_is_locked_separately_from_the_parent_pin():
    sid, _ = mk_student()
    db = SessionLocal(); s = db.query(Student).filter(Student.id == sid).one()
    s.parent_pin_hash = hash_password("4321"); phone = s.phone; db.commit(); db.close()
    for _ in range(5):
        assert client.post("/auth/student-login", json={"phone": phone, "password": "bad"}).status_code == 401
    assert client.post("/auth/student-login", json={"phone": phone, "password": "1234"}).status_code == 429
    assert _plogin(phone, "4321").status_code == 200             # the parent can still get in


def test_lockout_can_be_switched_off():
    _, phone = _parent()
    old = settings.pin_max_failures
    settings.pin_max_failures = 0
    try:
        for _ in range(8):
            assert _plogin(phone, "0000").status_code == 401
        assert _plogin(phone, "4321").status_code == 200
    finally:
        settings.pin_max_failures = old


# ============================ OTP cost abuse ============================
def _signup(phone, role="teacher"):
    if role == "teacher":
        return client.post("/auth/teacher-signup", json={"name": "Asha", "phone": phone, "password": "secret123"})
    return client.post("/auth/institute-signup", json={"name": "Inst", "owner_phone": phone, "password": "secret123"})


def test_repeat_signup_requests_inside_the_cooldown_send_one_message(sent):
    p = _phone()
    for _ in range(4):
        assert _signup(p).status_code == 200
    assert len(sent) == 1


def test_burning_a_code_does_not_buy_a_free_resend(sent):
    """5 wrong guesses + 1 burns the code; asking again straight away must NOT send another message."""
    p = _phone()
    _signup(p)
    for _ in range(6):
        client.post("/auth/teacher-signup/verify", json={"phone": p, "code": "000000"})
    assert _signup(p).status_code == 200
    assert len(sent) == 1


def test_per_phone_hourly_cap(sent):
    p = _phone()
    db = SessionLocal()
    for i in range(settings.otp_max_per_phone_per_hour):          # old enough to be past the 60s cooldown
        db.add(OtpCode(role="teacher_signup", phone=p, purpose="signup_verification", code_hash="x",
                       expires_at=datetime.utcnow(), created_at=datetime.utcnow() - timedelta(minutes=5 + i)))
    db.commit(); db.close()
    assert _signup(p).status_code == 200                          # same generic answer, but...
    assert sent == []                                              # ...nothing paid went out


def test_global_daily_ceiling_stops_sends_but_not_the_response(sent, monkeypatch):
    monkeypatch.setattr(settings, "otp_max_per_day_total", 3)
    for _ in range(3):
        assert _signup(_phone()).status_code == 200
    assert len(sent) == 3
    assert _signup(_phone()).status_code == 200
    assert len(sent) == 3                                          # 4th distinct phone: capped
    monkeypatch.setattr(settings, "otp_max_per_day_total", 0)      # 0 = off
    assert _signup(_phone()).status_code == 200
    assert len(sent) == 4


def test_otp_is_only_sent_to_indian_mobile_numbers(sent, monkeypatch):
    assert _signup("447911123456").status_code == 400              # UK number: refused up front, no junk row
    assert _signup("1234567").status_code == 400                   # too short to be a mobile
    assert sent == []
    assert _signup(_phone()).status_code == 200
    assert len(sent) == 1
    monkeypatch.setattr(settings, "otp_indian_numbers_only", False)
    assert _signup("447911123457").status_code == 200
    assert len(sent) == 2


def test_otp_endpoints_have_a_per_ip_limit(sent):
    with _limits(rate_limit_otp_per_min=2):
        assert _signup(_phone()).status_code == 200
        assert client.post("/auth/password-reset/request", json={"role": "teacher", "phone": _phone()}).status_code == 200
        r = _signup(_phone(), role="institute")
        assert r.status_code == 429 and int(r.headers["Retry-After"]) >= 1
    with _limits(rate_limit_otp_per_min=2, rate_limit_enabled=False):
        for _ in range(5):
            assert _signup(_phone()).status_code == 200


def test_password_reset_still_works_end_to_end(sent):
    tid, _ = mk_teacher()
    db = SessionLocal(); phone = db.query(Teacher).filter(Teacher.id == tid).one().phone; db.close()
    assert client.post("/auth/password-reset/request", json={"role": "teacher", "phone": phone}).status_code == 200
    code = re.search(r"code is (\d{6})", sent[0][2]).group(1)
    r = client.post("/auth/password-reset/confirm",
                    json={"role": "teacher", "phone": phone, "code": code, "new_password": "brandnew1"})
    assert r.status_code == 200 and r.json()["access_token"]
    assert client.post("/auth/login", json={"phone": phone, "password": "brandnew1"}).status_code == 200


def test_admin_login_locks_after_repeated_wrong_passwords_and_a_reset_lifts_it():
    from app.models import PlatformAdmin
    phone = _phone()
    db = SessionLocal()
    db.add(PlatformAdmin(phone=phone, hashed_password=hash_password("right-pass-1")))
    db.commit(); db.close()
    for _ in range(5):
        assert client.post("/admin/login", json={"phone": phone, "password": "bad"}).status_code == 401
    r = client.post("/admin/login", json={"phone": phone, "password": "right-pass-1"})
    assert r.status_code == 429                                   # locked even for the right password
    assert "Retry-After" in r.headers
    db = SessionLocal(); lockout.clear(db, lockout.ADMIN_LOGIN, phone); db.close()   # what the reset script does
    assert client.post("/admin/login", json={"phone": phone, "password": "right-pass-1"}).status_code == 200


def test_signup_resend_only_sends_to_unverified_signups_and_respects_the_cooldown(sent):
    phone = _phone()
    assert client.post("/auth/teacher-signup", json={"name": "T", "phone": phone, "password": "password1"}).status_code == 200
    n = len(sent)
    # right after signup a code just went out: the resend is refused by the cooldown and says so
    r = client.post("/auth/signup-resend", json={"role": "teacher", "phone": phone})
    assert r.status_code == 200 and r.json()["sent"] is False and len(sent) == n
    # unknown phone: same-shaped answer, nothing sent
    r2 = client.post("/auth/signup-resend", json={"role": "teacher", "phone": _phone()})
    assert r2.status_code == 200 and len(sent) == n
    assert client.post("/auth/signup-resend", json={"role": "student", "phone": phone}).status_code == 400
