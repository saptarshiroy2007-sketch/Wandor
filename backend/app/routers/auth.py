from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session
from datetime import datetime, timedelta
import logging
import re
import secrets

from sqlalchemy import func

from ..database import get_db, settings
from ..models import Teacher, Student, Institute, OtpCode
from ..schemas import (
    TeacherLogin, StudentLogin, ParentLogin, InstituteLogin, Token,
    TeacherSignup, InstituteSignup, PasswordChange, TeacherProfile, TeacherJoinInstitute,
    PasswordResetRequest, PasswordResetConfirm, SignupPending, PostSignupVerify,
    TeacherProfileUpdate, _profile_completion_pct,
    SignupResend,
)
from ..auth import verify_password, hash_password, create_access_token, get_current_teacher, _decode
from ..services.notify import notify
from ..services import subscriptions as subs
from ..services import lockout
from ..ratelimit import rate_limit
from ..models import Batch

router = APIRouter(prefix="/auth", tags=["auth"])

# Generic bearer scheme for the role-agnostic change-password endpoint.
# Does NOT enforce a specific tokenUrl so any role's token is accepted.
_any_bearer = OAuth2PasswordBearer(tokenUrl="/auth/login", auto_error=False)


_login_limit = [Depends(rate_limit("login", "rate_limit_login_per_min"))]
# Everything that can SEND a paid code (signup, password-reset request) gets its own, tighter per-IP bucket.
_otp_limit = [Depends(rate_limit("otp", "rate_limit_otp_per_min"))]


def _signup_pending(phone: str, reason: str | None) -> SignupPending:
    """`sent` is False when no new code went out (cooldown / caps); the screen then says why instead of
    pretending, and still lets the person enter a code they already have."""
    if reason is None:
        return SignupPending(phone=phone)
    return SignupPending(phone=phone, sent=False, message=_OTP_BLOCK_TEXT[reason])


def _unverified_detail(reason: str | None) -> str:
    """403 text for a right-password login on a phone that never finished verification. Only claims a new
    code was sent when one really was; otherwise says why not (an earlier code may still be valid)."""
    if reason is None:
        return "Phone not verified yet. We've sent a new code - verify it to activate your account."
    return "Phone not verified yet. " + _OTP_BLOCK_TEXT[reason] + (
        " If you already have a code, enter it to activate your account." if reason in ("cooldown", "hourly_cap") else "")


@router.post("/login", response_model=Token, dependencies=_login_limit)
def login(payload: TeacherLogin, db: Session = Depends(get_db)):
    lockout.begin_attempt(db, lockout.TEACHER_LOGIN, payload.phone)  # counted BEFORE the check, per phone
    teacher = db.query(Teacher).filter(Teacher.phone == payload.phone).first()
    if not teacher or not verify_password(payload.password, teacher.hashed_password):
        lockout.record_failure(db, lockout.TEACHER_LOGIN, payload.phone)
        raise HTTPException(status_code=401, detail="Wrong phone number or password")
    lockout.clear(db, lockout.TEACHER_LOGIN, payload.phone)
    if not teacher.phone_verified:
        # Credentials are right, but this account came from self-signup and never
        # finished OTP verification - see teacher_signup below. Sending a fresh code
        # here (rather than making them go back to the signup form) covers the
        # "signed up, got distracted, came back days later to log in" case smoothly.
        reason = _send_otp(db, "teacher_signup", teacher.phone, "signup_verification")
        raise HTTPException(status_code=403, detail=_unverified_detail(reason))
    token = create_access_token(teacher.id, role="teacher")
    return Token(access_token=token)


@router.post("/teacher-signup", response_model=SignupPending, dependencies=_otp_limit)
def teacher_signup(payload: TeacherSignup, db: Session = Depends(get_db)):
    """Self-service signup for an INDEPENDENT teacher (institute_id stays None).
    Students never get an equivalent endpoint - they're only ever created by a
    teacher or institute admin, never self-registering.

    Creates the row immediately but with phone_verified=False and NO token - the
    account exists but can't log in (see login()'s check below) until
    POST /auth/teacher-signup/verify confirms the OTP sent here. If an unverified
    row already exists for this phone (they started signup, got distracted, came
    back), this resends a fresh code against the SAME row instead of 400ing - only
    a phone that's already fully verified blocks a repeat signup."""
    _require_sendable_number(payload.phone)
    existing = db.query(Teacher).filter(Teacher.phone == payload.phone).first()
    if existing and existing.phone_verified:
        raise HTTPException(status_code=400, detail="A teacher with this phone already exists")

    if existing:
        teacher = existing
        teacher.name = payload.name
        teacher.hashed_password = hash_password(payload.password)
    else:
        teacher = Teacher(
            institute_id=None,
            name=payload.name,
            phone=payload.phone,
            hashed_password=hash_password(payload.password),
            phone_verified=False,
        )
        db.add(teacher)
    db.commit()

    return _signup_pending(payload.phone, _send_otp(db, "teacher_signup", payload.phone, "signup_verification"))


@router.post("/signup-resend", response_model=SignupPending, dependencies=_otp_limit)
def signup_resend(payload: SignupResend, db: Session = Depends(get_db)):
    """\"Send the code again\" on the signup verify screen, which only has the phone number. Uses the same
    cooldown / hourly / daily caps as every other code send (so it cannot be used to burn the SMS budget),
    and answers the same way whether or not a pending signup exists for the phone: it only ever sends to an
    UNVERIFIED account, and never says whether one was found."""
    _require_sendable_number(payload.phone)
    if payload.role == "teacher":
        acct = db.query(Teacher).filter(Teacher.phone == payload.phone).first()
        otp_role = "teacher_signup"
    elif payload.role == "institute_admin":
        acct = db.query(Institute).filter(Institute.owner_phone == payload.phone).first()
        otp_role = "institute_signup"
    else:
        raise HTTPException(status_code=400, detail="Unknown role")
    if not acct or acct.phone_verified:
        return SignupPending(phone=payload.phone, message="If this number has a signup waiting, a new code is on its way.")
    return _signup_pending(payload.phone, _send_otp(db, otp_role, payload.phone, "signup_verification"))


@router.post("/teacher-signup/verify", response_model=Token, dependencies=_login_limit)
def teacher_signup_verify(payload: PostSignupVerify, db: Session = Depends(get_db)):
    teacher = db.query(Teacher).filter(Teacher.phone == payload.phone).first()
    if not teacher:
        raise HTTPException(status_code=404, detail="No pending signup for this phone")
    if teacher.phone_verified:
        raise HTTPException(status_code=400, detail="This phone is already verified - just log in")

    _consume_otp(db, "teacher_signup", payload.phone, payload.code, "signup_verification")
    teacher.phone_verified = True
    # Independent teachers pay for themselves, so they get their own trial. (A teacher
    # verifying with an institute_id would be covered by the institute - not possible
    # via self-signup today, but owner_for_teacher handles it correctly either way.)
    subs.start_trial(db, subs.owner_for_teacher(teacher))
    db.commit()

    token = create_access_token(teacher.id, role="teacher")
    return Token(access_token=token)


@router.post("/institute-signup", response_model=SignupPending, dependencies=_otp_limit)
def institute_signup(payload: InstituteSignup, db: Session = Depends(get_db)):
    """Self-service institute signup - creates the Institute row and activates its
    login password in one request, replacing the old manual DB-insert +
    scripts/set_institute_password.py bootstrap. That script still works as a
    fallback/admin tool but is no longer the only way in.

    Same phone_verified gate as teacher_signup above - see that docstring for the
    resend-on-repeat-signup behavior, which works identically here."""
    _require_sendable_number(payload.owner_phone)
    existing = db.query(Institute).filter(Institute.owner_phone == payload.owner_phone).first()
    if existing and existing.phone_verified:
        raise HTTPException(status_code=400, detail="An institute with this phone already exists")

    if existing:
        institute = existing
        institute.name = payload.name
        institute.hashed_password = hash_password(payload.password)
    else:
        institute = Institute(
            name=payload.name,
            owner_phone=payload.owner_phone,
            hashed_password=hash_password(payload.password),
            phone_verified=False,
        )
        db.add(institute)
    db.commit()

    return _signup_pending(payload.owner_phone, _send_otp(db, "institute_signup", payload.owner_phone, "signup_verification"))


@router.post("/institute-signup/verify", response_model=Token, dependencies=_login_limit)
def institute_signup_verify(payload: PostSignupVerify, db: Session = Depends(get_db)):
    institute = db.query(Institute).filter(Institute.owner_phone == payload.phone).first()
    if not institute:
        raise HTTPException(status_code=404, detail="No pending signup for this phone")
    if institute.phone_verified:
        raise HTTPException(status_code=400, detail="This phone is already verified - just log in")

    _consume_otp(db, "institute_signup", payload.phone, payload.code, "signup_verification")
    institute.phone_verified = True
    subs.start_trial(db, subs.owner_for_institute(institute))
    db.commit()

    token = create_access_token(institute.id, role="institute_admin")
    return Token(access_token=token)


def _account_label(db: Session, s: Student) -> str:
    """Human label for the 'which account?' picker: who the student studies with, and the batch."""
    if s.institute_id:
        inst = db.query(Institute).filter(Institute.id == s.institute_id).first()
        who = inst.name if inst else "Institute"
    else:
        t = db.query(Teacher).filter(Teacher.id == s.teacher_id).first() if s.teacher_id else None
        who = t.name if t else "Teacher"
    batch = db.query(Batch.name).filter(Batch.id == s.batch_id).scalar() if s.batch_id else None
    return f"{who} - {batch}" if batch else who


def _resolve_student(db: Session, phone: str, secret: str, hash_attr: str,
                     institute_id: str | None, student_id: str | None, scope: str) -> Student:
    """Student.phone is only unique per tenant, so one phone can match several students (a kid
    with two tutors). The old code took .first() and checked the secret against only that row:
    the second tutor's student could never log in, or - when two PINs happened to match - landed in
    the OTHER tenant's account. Now every matching row is checked; if exactly one accepts the
    secret that's the account, if several do the client gets a 409 + choices and retries with
    student_id. A wrong secret is always the same generic 401.

    Guessing is capped per phone number (services/lockout.py): the try is counted BEFORE the secret is
    checked, so after `pin_max_failures` wrong tries the number is locked (429) - even for the right secret -
    until the lock runs out or a teacher/admin resets the PIN."""
    lockout.begin_attempt(db, scope, phone)
    q = db.query(Student).filter(Student.phone == phone)
    if institute_id:
        q = q.filter(Student.institute_id == institute_id)
    if student_id:
        q = q.filter(Student.id == student_id)
    hits = [s for s in q.all()
            if getattr(s, hash_attr) and verify_password(secret, getattr(s, hash_attr))]
    if not hits:
        lockout.record_failure(db, scope, phone)
        raise HTTPException(status_code=401, detail="Wrong phone number or password" if hash_attr == "hashed_password"
                            else "Wrong phone number or PIN")
    lockout.clear(db, scope, phone)  # right secret: forget the earlier wrong tries
    if len(hits) > 1:
        raise HTTPException(status_code=409, detail={
            "message": "More than one account uses this number and PIN. Pick yours.",
            "choices": [{"student_id": s.id, "label": _account_label(db, s)} for s in hits],
        })
    return hits[0]


@router.post("/student-login", response_model=Token, dependencies=_login_limit)
def student_login(payload: StudentLogin, db: Session = Depends(get_db)):
    """Students log in with phone + the PIN/password their teacher set when adding them
    (see POST /students). If a student was added before login existed and has no
    hashed_password yet, this correctly rejects until a teacher sets one via
    POST /students/{id}/set-password.

    Lenient cross-tenant fix: if institute_id is provided in the payload, the query is
    scoped to that institute so two students at two different institutes sharing a phone
    number don't collide. If institute_id is omitted, the old single-query behaviour
    applies (first DB match wins), which is fine for single-institute deployments."""
    student = _resolve_student(db, payload.phone, payload.password, "hashed_password",
                               payload.institute_id, payload.student_id, lockout.STUDENT_LOGIN)
    token = create_access_token(student.id, role="student")
    return Token(access_token=token)


@router.post("/parent-login", response_model=Token, dependencies=_login_limit)
def parent_login(payload: ParentLogin, db: Session = Depends(get_db)):
    """Parents log in with their child's phone + the parent PIN a teacher set via
    POST /students/{id}/set-parent-pin. Same not-yet-activated handling as student
    login: if parent_pin_hash is null, this correctly rejects until a teacher sets one.
    NOTE: student.phone is only unique within an institute (not globally) - provide
    institute_id in the payload to avoid cross-tenant collision (see student_login)."""
    student = _resolve_student(db, payload.student_phone, payload.pin, "parent_pin_hash",
                               payload.institute_id, payload.student_id, lockout.PARENT_PIN)
    token = create_access_token(student.id, role="parent")
    return Token(access_token=token)


@router.post("/institute-login", response_model=Token, dependencies=_login_limit)
def institute_login(payload: InstituteLogin, db: Session = Depends(get_db)):
    """Institute-admin login (owner_phone + Institute.hashed_password) - a separate
    credential from any Teacher row. If hashed_password is null, the owner's login
    hasn't been activated yet - see backend/scripts/set_institute_password.py."""
    lockout.begin_attempt(db, lockout.INSTITUTE_LOGIN, payload.phone)  # counted BEFORE the check, per phone
    institute = db.query(Institute).filter(Institute.owner_phone == payload.phone).first()
    if not institute or not institute.hashed_password or not verify_password(payload.password, institute.hashed_password):
        lockout.record_failure(db, lockout.INSTITUTE_LOGIN, payload.phone)
        raise HTTPException(status_code=401, detail="Wrong phone number or password")
    lockout.clear(db, lockout.INSTITUTE_LOGIN, payload.phone)
    if not institute.phone_verified:
        reason = _send_otp(db, "institute_signup", institute.owner_phone, "signup_verification")
        raise HTTPException(status_code=403, detail=_unverified_detail(reason))
    token = create_access_token(institute.id, role="institute_admin")
    return Token(access_token=token)


def _teacher_to_profile(teacher: Teacher) -> TeacherProfile:
    return TeacherProfile(
        id=teacher.id, name=teacher.name, phone=teacher.phone, institute_id=teacher.institute_id,
        institute_name=teacher.institute.name if teacher.institute else None,
        bio=teacher.bio, photo_url=teacher.photo_url, education=teacher.education, email=teacher.email,
        profile_completion_pct=_profile_completion_pct(teacher.bio, teacher.photo_url, teacher.education, teacher.email),
    )


@router.get("/me", response_model=TeacherProfile)
def get_teacher_profile(teacher: Teacher = Depends(get_current_teacher)):
    """Return the authenticated teacher's own profile data, including the "My
    Profile" fields (bio/photo/education/email) and a completion percentage across
    them. Students/parents/institute-admins each have their own /me endpoints on
    their respective routers — this one is teacher-only (get_current_teacher
    enforces that)."""
    return _teacher_to_profile(teacher)


@router.patch("/me", response_model=TeacherProfile)
def update_teacher_profile(
    payload: TeacherProfileUpdate,
    db: Session = Depends(get_db),
    teacher: Teacher = Depends(get_current_teacher),
):
    """Updates whichever "My Profile" fields were sent - None values are left
    untouched, not cleared, since a partial edit (e.g. just adding a bio) shouldn't
    silently wipe fields the caller didn't mention. To actually clear a field, send
    an empty string, not omit it."""
    if payload.name is not None:
        teacher.name = payload.name
    if payload.bio is not None:
        teacher.bio = payload.bio
    if payload.education is not None:
        teacher.education = payload.education
    if payload.email is not None:
        teacher.email = payload.email
    db.commit()
    db.refresh(teacher)
    return _teacher_to_profile(teacher)


@router.post("/teacher/join-institute", response_model=TeacherProfile)
def join_institute(
    payload: TeacherJoinInstitute,
    db: Session = Depends(get_db),
    teacher: Teacher = Depends(get_current_teacher),
):
    """Reconciles the orphaned-account case: an independent teacher (see TeacherSignup)
    who later needs to join an institute. Teacher.phone is globally unique, so the
    institute admin's POST /institute/teachers can't just create a second row for the
    same phone - it 400s (see the friendlier error there). This is the other side of
    that: the teacher, from their own already-logged-in independent account, attaches
    themselves to an institute by proving they know its login credentials.

    Converts this SAME teacher row in place (institute_id gets set) rather than
    creating a new one, so nothing about the teacher's existing account - their id,
    password, phone - changes. Existing bearer tokens keep working since the token
    only encodes the teacher id and role, not institute_id (that's read fresh from
    the DB on every request)."""
    if teacher.institute_id is not None:
        raise HTTPException(
            status_code=400,
            detail="Your account is already attached to an institute. Ask that institute's "
                   "admin to remove you first if you need to switch.",
        )

    institute = db.query(Institute).filter(Institute.owner_phone == payload.institute_owner_phone).first()
    if not institute or not institute.hashed_password or not verify_password(payload.institute_password, institute.hashed_password):
        raise HTTPException(status_code=401, detail="Wrong institute phone number or password")

    # Billing: after joining, the institute pays and this teacher's own subscription
    # would silently keep charging for nothing - so make them cancel it first. And the
    # teacher takes up a seat on the institute's plan.
    own_sub = subs.get_subscription(db, subs.owner_for_teacher(teacher))
    if own_sub and own_sub.razorpay_subscription_id and own_sub.status in ("active", "past_due") \
            and not own_sub.cancel_at_period_end:
        raise HTTPException(
            status_code=409,
            detail="Cancel your personal subscription in Billing before joining an institute - "
                   "the institute's plan will cover you instead.",
        )
    subs.assert_can_add_teacher(db, subs.owner_for_institute(institute))

    teacher.institute_id = institute.id
    db.commit()
    db.refresh(teacher)

    return _teacher_to_profile(teacher)


@router.post("/change-password")
def change_password(
    payload: PasswordChange,
    token: str = Depends(_any_bearer),
    db: Session = Depends(get_db),
):
    """Self-service password change for teacher, student, and institute_admin.
    Parent tokens are rejected (parents don't have their own password — their PIN
    is set by a teacher via POST /students/{id}/set-parent-pin).

    The JWT is decoded directly here rather than using a role-specific dependency so
    a single endpoint handles all three writable role types without duplicating the
    route three times. The role claim in the token determines which DB model to update.
    """
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")

    jwt_payload = _decode(token)
    role = jwt_payload.get("role")
    sub = jwt_payload.get("sub")

    if role == "parent":
        raise HTTPException(status_code=403, detail="Parents do not have a self-managed password. Ask a teacher to update your PIN.")

    if role == "teacher":
        user = db.query(Teacher).filter(Teacher.id == sub).first()
    elif role == "student":
        user = db.query(Student).filter(Student.id == sub).first()
    elif role == "institute_admin":
        user = db.query(Institute).filter(Institute.id == sub).first()
    else:
        raise HTTPException(status_code=401, detail="Unrecognised role")

    if user is None:
        raise HTTPException(status_code=401, detail="User not found")

    if not user.hashed_password or not verify_password(payload.old_password, user.hashed_password):
        raise HTTPException(status_code=400, detail="Current password is incorrect")

    user.hashed_password = hash_password(payload.new_password)
    db.commit()
    return {"ok": True}


# ---------- Shared OTP plumbing (password reset AND signup verification) ----------
OTP_TTL_MINUTES = 10
OTP_REQUEST_COOLDOWN_SECONDS = 60  # don't let someone spam-request codes for the same account
MAX_OTP_ATTEMPTS = 5  # wrong-code guesses before an OTP is burned and a fresh one is required

_OTP_MESSAGES = {
    "password_reset": "Your Wandor password reset code is {code}. It expires in {mins} minutes. Don't share this with anyone.",
    "signup_verification": "Your Wandor verification code is {code}. It expires in {mins} minutes. Don't share this with anyone.",
}


def _lookup_account(role: str, phone: str, institute_id: str | None, db: Session):
    """Same role -> model mapping as change_password's JWT-based lookup, but keyed by
    phone (pre-auth, since this is how a locked-out user gets back in, or a not-yet-
    verified signup gets confirmed) instead of a token's sub claim. For role="student",
    institute_id disambiguates - Student.phone isn't globally unique, same as
    StudentLogin/ParentLogin already handle. "teacher_signup"/"institute_signup" are
    just the password-reset roles under a different tag (see _send_otp) - map them
    to the same lookup as "teacher"/"institute_admin"."""
    if role in ("teacher", "teacher_signup"):
        return db.query(Teacher).filter(Teacher.phone == phone).first()
    if role in ("institute_admin", "institute_signup"):
        return db.query(Institute).filter(Institute.owner_phone == phone).first()
    if role == "student":
        q = db.query(Student).filter(Student.phone == phone)
        if institute_id:
            q = q.filter(Student.institute_id == institute_id)
        return q.first()
    return None


_log = logging.getLogger(__name__)
_INDIAN_MOBILE = re.compile(r"^[6-9]\d{9}$")  # phones are stored as bare digits (schemas.normalize_phone)


_NOT_INDIAN_TEXT = ("We can only send codes to Indian mobile numbers (10 digits, starting with 6, 7, 8 or 9). "
                    "Check the number you typed.")
_OTP_BLOCK_TEXT = {
    "not_indian": _NOT_INDIAN_TEXT,
    "cooldown": "A code was just sent to this number. Wait a minute before asking for another.",
    "hourly_cap": "Too many codes have been requested for this number. Try again in an hour.",
    "daily_cap": "We can't send codes right now. Try again later.",
}


def _require_sendable_number(phone: str) -> None:
    """Refuse a number we will never send a code to BEFORE doing anything for it (no junk signup row, no fake
    'code sent' screen). Says nothing about whether an account exists, so it is safe on every OTP endpoint."""
    if settings.otp_indian_numbers_only and not _INDIAN_MOBILE.match(phone):
        raise HTTPException(status_code=400, detail=_NOT_INDIAN_TEXT)


def _otp_block_reason(db: Session, phone: str) -> str | None:
    """Every code is a paid WhatsApp/SMS message, and several endpoints will happily send one to a phone
    number the caller typed in (signup) - so this is the wallet guard. Returns why a code must NOT be sent,
    or None when it may be:
      - "not_indian": the number isn't an Indian mobile (OTP_INDIAN_NUMBERS_ONLY): no burning money on
        international numbers;
      - "cooldown": ANY code for this number was made in the last OTP_REQUEST_COOLDOWN_SECONDS, used up or not.
        (The old check only looked at unused codes, so burning one with 5 wrong guesses bought an instant free resend.)
      - "hourly_cap": this number already got OTP_MAX_PER_PHONE_PER_HOUR codes in the last hour (any role/purpose);
      - "daily_cap": OTP_MAX_PER_DAY_TOTAL codes went out in the last 24h in total (a bounded bill, at the price
        that a sustained attack can stop real users getting codes until it eases; a loud warning is logged).
    Signup and login tell the person the reason (they typed the number themselves, nothing is revealed).
    Password reset keeps one generic answer, since a cooldown there would reveal that an account exists."""
    now = datetime.utcnow()
    if settings.otp_indian_numbers_only and not _INDIAN_MOBILE.match(phone):
        return "not_indian"
    mine = db.query(OtpCode).filter(OtpCode.phone == phone)
    if mine.filter(OtpCode.created_at >= now - timedelta(seconds=OTP_REQUEST_COOLDOWN_SECONDS)).first():
        return "cooldown"
    if settings.otp_max_per_phone_per_hour > 0 and \
            mine.filter(OtpCode.created_at >= now - timedelta(hours=1)).count() >= settings.otp_max_per_phone_per_hour:
        return "hourly_cap"
    if settings.otp_max_per_day_total > 0:
        today = db.query(func.count(OtpCode.id)).filter(OtpCode.created_at >= now - timedelta(hours=24)).scalar() or 0
        if today >= settings.otp_max_per_day_total:
            _log.warning("OTP daily ceiling (%s) reached: no more codes are being sent. Either a real spike or "
                         "someone is abusing the signup / password-reset endpoints.", settings.otp_max_per_day_total)
            return "daily_cap"
    return None


def _send_otp(db: Session, role: str, phone: str, purpose: str, institute_id: str | None = None) -> str | None:
    """Generates, hashes, stores, and sends a fresh OTP - shared by password-reset
    request and both signup-verify flows. Does nothing when _otp_block_reason says no.
    Returns None when a code went out, else the reason ("cooldown", "hourly_cap", ...) so signup and
    login can say so; password reset ignores it and keeps its generic answer."""
    reason = _otp_block_reason(db, phone)
    if reason:
        return reason

    code = f"{secrets.randbelow(1_000_000):06d}"  # secrets, not random - this gates account access
    db.add(OtpCode(
        role=role, phone=phone, institute_id=institute_id, purpose=purpose,
        code_hash=hash_password(code),
        expires_at=datetime.utcnow() + timedelta(minutes=OTP_TTL_MINUTES),
    ))
    db.commit()

    msg = _OTP_MESSAGES[purpose].format(code=code, mins=OTP_TTL_MINUTES)
    notify(phone, msg, f"{purpose}_otp")
    return None


def _consume_otp(db: Session, role: str, phone: str, code: str, purpose: str) -> None:
    """Verifies a code against the most recent unconsumed, unexpired OTP for this
    role+phone+purpose and marks it used. Raises HTTPException on any failure
    (nothing found/expired, too many attempts, wrong code) - callers just call this
    and then do whatever the successful side-effect is (change password, mark phone
    verified, etc)."""
    otp = db.query(OtpCode).filter(
        OtpCode.role == role, OtpCode.phone == phone, OtpCode.purpose == purpose,
        OtpCode.consumed_at.is_(None), OtpCode.expires_at >= datetime.utcnow(),
    ).order_by(OtpCode.created_at.desc()).first()

    if not otp:
        raise HTTPException(status_code=400, detail="Invalid or expired code. Request a new one.")

    if otp.attempts >= MAX_OTP_ATTEMPTS:
        otp.consumed_at = datetime.utcnow()  # burn it - no more guesses against this code
        db.commit()
        raise HTTPException(status_code=400, detail="Too many incorrect attempts. Request a new code.")

    if not verify_password(code, otp.code_hash):
        otp.attempts += 1
        db.commit()
        raise HTTPException(status_code=400, detail="Incorrect code")

    otp.consumed_at = datetime.utcnow()
    db.commit()


@router.post("/password-reset/request", dependencies=_otp_limit)
def request_password_reset(payload: PasswordResetRequest, db: Session = Depends(get_db)):
    """Sends a 6-digit OTP over WhatsApp (SMS fallback, same as every other
    notification in this app - see services/notify.py) to reset a forgotten password.
    Always returns the same generic message regardless of whether the phone/role
    actually matches an account - this is deliberate, so this endpoint can't be used
    to probe which phone numbers have accounts (account enumeration)."""
    if payload.role not in ("teacher", "student", "institute_admin"):
        raise HTTPException(status_code=400, detail="Invalid role")

    _require_sendable_number(payload.phone)
    generic_response = {"message": "If that account exists, a code has been sent. Nothing after a few minutes? "
                                   "Wait a minute and try again, or ask your teacher or institute."}
    account = _lookup_account(payload.role, payload.phone, payload.institute_id, db)
    if not account:
        return generic_response

    _send_otp(db, payload.role, payload.phone, "password_reset", payload.institute_id)
    return generic_response


@router.post("/password-reset/confirm", response_model=Token, dependencies=_login_limit)
def confirm_password_reset(payload: PasswordResetConfirm, db: Session = Depends(get_db)):
    """Verifies the OTP and, if valid, sets the new password AND logs the user in
    immediately (returns a real access token) - no reason to make someone who just
    proved account ownership go type their brand-new password into a login form too."""
    if payload.role not in ("teacher", "student", "institute_admin"):
        raise HTTPException(status_code=400, detail="Invalid role")

    _consume_otp(db, payload.role, payload.phone, payload.code, "password_reset")

    account = _lookup_account(payload.role, payload.phone, payload.institute_id, db)
    if not account:
        # Account was deleted between requesting and confirming the OTP - vanishingly
        # rare, but the OTP is already consumed by _consume_otp above either way.
        raise HTTPException(status_code=404, detail="Account not found")

    account.hashed_password = hash_password(payload.new_password)
    if payload.role == "student":
        lockout.clear_student(db, account.phone)  # they proved ownership: lift any wrong-guess lock
    else:
        lockout.clear_staff(db, payload.phone)  # same for a teacher / institute owner locked out of login
    db.commit()

    token = create_access_token(account.id, role=payload.role)
    return Token(access_token=token)
