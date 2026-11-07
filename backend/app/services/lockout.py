"""Per-account lockout for secrets a person can guess: parent PINs and student logins.

Why it exists: the only brake on POST /auth/parent-login was the per-IP rate limit (10/min). A 4-digit PIN
has 10,000 values, so one IP gets through them in under a day and a handful of IPs in minutes. This adds a
limit on the TARGET: after `pin_max_failures` wrong tries on one phone number, that phone is locked, and each
repeat lock lasts twice as long (15 min, 30, 60 ... capped at `pin_lockout_max_hours`).

How it works, on purpose:
- The try is COUNTED BEFORE the secret is checked (begin_attempt), with an atomic `failures = failures + 1`.
  Counting after the check would let a burst of parallel requests all pass the check before any failure was
  recorded. Reserving the slot first means at most `pin_max_failures` checks happen per window, however many
  requests arrive at once.
- Keyed by phone, not by account: a number with no account behaves exactly like one with an account (no way to
  probe which phones exist), and changing institute_id / student_id in the request doesn't dodge the counter.
- State lives in the database (table auth_lockouts), so it holds across workers and restarts.
- A correct secret clears the counter. A teacher/admin setting a new PIN/password clears it too (clear_student).

Trade-off, stated plainly: anyone who knows a phone number can lock that parent out of their own login for a
while by guessing wrong. The lock is short at first, a teacher can lift it instantly by resetting the PIN, and
the alternative is a guessable PIN. Teacher and institute-owner logins are covered too (same counter, their own
scopes); they get out with "Forgot password" (the OTP lifts the lock) instead of asking someone else.
"""
import secrets
from datetime import datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..database import settings
from ..models import AuthLockout

PARENT_PIN = "parent_pin"
STUDENT_LOGIN = "student_login"
TEACHER_LOGIN = "teacher_login"
INSTITUTE_LOGIN = "institute_login"
ADMIN_LOGIN = "admin_login"

# What a locked person is told to do next. A parent or student cannot reset anything themselves (a teacher or
# the institute does it), so they are pointed there; a teacher or institute owner can use "Forgot password",
# whose OTP proves they own the number and lifts the lock at once.
_HINTS = {
    PARENT_PIN: "or ask your child's teacher to reset the PIN.",
    STUDENT_LOGIN: "or ask your teacher to reset your password.",
    TEACHER_LOGIN: "or tap \"Forgot password\" to reset it with a code sent to your phone.",
    INSTITUTE_LOGIN: "or tap \"Forgot password\" to reset it with a code sent to your phone.",
    # Platform admins have no OTP reset on purpose; the lock simply times out (it doubles on repeat).
    ADMIN_LOGIN: "or reset the password from the server with scripts/create_platform_admin.py.",
}
_PURGE_AFTER = timedelta(days=3)  # longer than any lock (max 24h) + window


def _now() -> datetime:
    return datetime.utcnow()


def _lock_duration(lock_count: int) -> timedelta:
    minutes = settings.pin_lockout_minutes * (2 ** min(lock_count, 20))
    return timedelta(minutes=min(minutes, settings.pin_lockout_max_hours * 60))


def _locked_error(until: datetime, scope: str = STUDENT_LOGIN) -> HTTPException:
    secs = max(1, int((until - _now()).total_seconds()))
    mins = (secs + 59) // 60
    return HTTPException(
        status_code=429,
        detail=f"Too many wrong attempts. Try again in {mins} minute{'s' if mins != 1 else ''}, "
               f"{_HINTS.get(scope, _HINTS[STUDENT_LOGIN])}",
        headers={"Retry-After": str(secs)},
    )


def _row(db: Session, scope: str, key: str) -> AuthLockout:
    row = db.query(AuthLockout).filter(AuthLockout.scope == scope, AuthLockout.key == key).first()
    if row:
        return row
    try:
        row = AuthLockout(scope=scope, key=key, failures=0, window_started_at=_now(), updated_at=_now())
        db.add(row)
        db.commit()
    except IntegrityError:  # another request created it first
        db.rollback()
        row = db.query(AuthLockout).filter(AuthLockout.scope == scope, AuthLockout.key == key).one()
    return row


def _lock(db: Session, row: AuthLockout) -> datetime:
    until = _now() + _lock_duration(row.lock_count)
    db.execute(update(AuthLockout).where(AuthLockout.id == row.id).values(
        locked_until=until, failures=0, lock_count=AuthLockout.lock_count + 1, updated_at=_now()))
    db.commit()
    return until


def begin_attempt(db: Session, scope: str, key: str) -> None:
    """Call BEFORE checking the secret. Raises 429 if this key is locked; otherwise reserves one try."""
    if settings.pin_max_failures <= 0:
        return
    if secrets.randbelow(200) == 0:  # cheap housekeeping so junk keys (made-up phone numbers) don't pile up
        db.query(AuthLockout).filter(AuthLockout.updated_at < _now() - _PURGE_AFTER).delete(synchronize_session=False)
        db.commit()
    now = _now()
    row = _row(db, scope, key)
    if row.locked_until and row.locked_until > now:
        raise _locked_error(row.locked_until, scope)
    if now - row.window_started_at > timedelta(minutes=settings.pin_failure_window_minutes):
        db.execute(update(AuthLockout).where(AuthLockout.id == row.id).values(failures=0, window_started_at=now))
        db.commit()
    db.execute(update(AuthLockout).where(AuthLockout.id == row.id).values(
        failures=AuthLockout.failures + 1, updated_at=now))
    db.commit()
    db.refresh(row)
    if row.failures > settings.pin_max_failures:  # only reachable when requests raced past the limit
        raise _locked_error(_lock(db, row), scope)


def record_failure(db: Session, scope: str, key: str) -> None:
    """Call after a WRONG secret. Locks the key once it has used up its tries."""
    if settings.pin_max_failures <= 0:
        return
    row = db.query(AuthLockout).filter(AuthLockout.scope == scope, AuthLockout.key == key).first()
    if row and row.failures >= settings.pin_max_failures and not (row.locked_until and row.locked_until > _now()):
        _lock(db, row)


def clear(db: Session, scope: str, key: str, commit: bool = True) -> None:
    """A correct secret, or a reset by someone entitled to reset it: forget every wrong try and lock."""
    db.query(AuthLockout).filter(AuthLockout.scope == scope, AuthLockout.key == key).delete(synchronize_session=False)
    if commit:
        db.commit()


def clear_staff(db: Session, phone: str, commit: bool = False) -> None:
    """A teacher / institute owner proved they own this phone (password-reset OTP): lift their login locks."""
    for scope in (TEACHER_LOGIN, INSTITUTE_LOGIN):
        clear(db, scope, phone, commit=False)
    if commit:
        db.commit()


def clear_student(db: Session, phone: str, commit: bool = False) -> None:
    """Teacher/admin set a new PIN or password for this student: lift both locks. The caller commits."""
    for scope in (PARENT_PIN, STUDENT_LOGIN):
        clear(db, scope, phone, commit=False)
    if commit:
        db.commit()
