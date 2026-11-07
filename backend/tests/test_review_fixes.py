"""Regression tests for the 2026-11-01 review fixes (see HANDOFF.md, last section).

Run from backend/:   python -m pytest tests/test_review_fixes.py -q
Reuses the helpers and the fake Razorpay from test_billing_flow.
"""
from pathlib import Path

from starlette.requests import Request

from tests.test_billing_flow import (  # noqa: F401  (import sets env + creates schema)
    client, FAKE, mk_teacher, _upgradable,
)
from app import ratelimit
from app.database import settings

PDF = b"%PDF-1.4\n<html><script>alert(1)</script></html>"   # valid magic bytes, hostile filename below
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


def _cleanup(url: str):
    p = Path(settings.upload_dir) / url.rsplit("/", 1)[-1]
    if p.exists():
        p.unlink()


def test_upload_extension_comes_from_the_file_bytes_not_the_client_filename():
    _tid, h = mk_teacher(trial=True)
    r = client.post("/uploads/test-document", headers=h, files={"file": ("evil.html", PDF, "application/pdf")})
    assert r.status_code == 200, r.text
    try:
        assert r.json()["url"].endswith(".pdf"), r.json()      # was ".html": served as HTML from the API origin
    finally:
        _cleanup(r.json()["url"])

    r = client.post("/uploads/profile-photo/teacher", headers=h, files={"file": ("p.svg", PNG, "image/png")})
    assert r.status_code == 200, r.text
    try:
        assert r.json()["url"].endswith(".png"), r.json()
    finally:
        _cleanup(r.json()["url"])


def test_upload_with_html_bytes_is_still_rejected():
    _tid, h = mk_teacher(trial=True)
    r = client.post("/uploads/test-document", headers=h, files={"file": ("a.pdf", b"<html></html>", "application/pdf")})
    assert r.status_code == 400


def test_upgrade_refuses_a_price_that_changed_since_the_quote_and_creates_no_order():
    _tid, h, _sid = _upgradable("basic", "monthly", days_left=15)
    quote = client.post("/billing/upgrade/quote", headers=h, json={"plan": "pro"}).json()
    orders_before = len(FAKE.orders)

    stale = client.post("/billing/upgrade", headers=h, json={"plan": "pro", "expected_total_paise": quote["total_paise"] + 100})
    assert stale.status_code == 409 and "price changed" in stale.json()["detail"].lower()
    assert len(FAKE.orders) == orders_before                    # nothing created, nobody charged

    ok = client.post("/billing/upgrade", headers=h, json={"plan": "pro", "expected_total_paise": quote["total_paise"]})
    assert ok.status_code == 200, ok.text
    assert ok.json()["total_paise"] == quote["total_paise"]

    # still optional: omitting it behaves as before
    _tid2, h2, _sid2 = _upgradable("basic", "monthly", days_left=15)
    assert client.post("/billing/upgrade", headers=h2, json={"plan": "pro"}).status_code == 200


def _req(client_ip="10.0.0.1", xff=None):
    headers = [(b"x-forwarded-for", xff.encode())] if xff else []
    return Request({"type": "http", "headers": headers, "client": (client_ip, 1234), "method": "POST", "path": "/"})


def test_rate_limit_identity_uses_the_proxy_appended_hop_only_when_enabled():
    assert ratelimit._identity(_req("10.0.0.1", "6.6.6.6, 203.0.113.9")) == "ip:10.0.0.1"   # default: unchanged
    settings.rate_limit_trust_forwarded_for = True
    try:
        # the LAST hop is what our own proxy saw; the first can be spoofed by the client
        assert ratelimit._identity(_req("10.0.0.1", "6.6.6.6, 203.0.113.9")) == "ip:203.0.113.9"
        assert ratelimit._identity(_req("10.0.0.1")) == "ip:10.0.0.1"                       # no header: fall back
    finally:
        settings.rate_limit_trust_forwarded_for = False


def test_teacher_can_read_a_students_test_results_but_only_for_their_own_students():
    from datetime import datetime
    from app.models import Test, TestAttempt
    tid, h = mk_teacher(trial=True)
    other_tid, other_h = mk_teacher(trial=True)
    b = client.post("/batches", headers=h, json={"name": "PerfB"}).json()
    s = client.post("/students", headers=h, json={"name": "Perf Kid", "phone": "9811100001", "batch_id": b["id"], "password": "1234"})
    assert s.status_code == 200, s.text
    sid = s.json()["id"]
    from app.database import SessionLocal
    db = SessionLocal()
    t = Test(title="Unit 1", test_type="mcq_auto", duration_minutes=10, teacher_id=tid)
    db.add(t); db.commit()
    db.add(TestAttempt(test_id=t.id, student_id=sid, submitted_at=datetime.utcnow(), score=7, max_score=10))
    db.add(TestAttempt(test_id=t.id, student_id=sid))      # in progress: must not be listed
    db.commit(); db.close()

    r = client.get(f"/students/{sid}/tests", headers=h)
    assert r.status_code == 200, r.text
    assert [(x["test_title"], x["score"], x["max_score"]) for x in r.json()] == [("Unit 1", 7.0, 10.0)]
    assert client.get(f"/students/{sid}/tests", headers=other_h).status_code == 404   # another teacher's student
