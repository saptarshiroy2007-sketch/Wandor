from datetime import datetime, timedelta
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import and_, case, func
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import AdminAuditLog, Batch, FeePayment, FeeRecord, Institute, TeacherBatchAssignment, Invoice, PlatformAdmin, Student, Subscription, Teacher
from ..schemas import (
    AdminAccount, AdminBan, AdminExtendGrace, AdminLogin, AdminMoney, AdminRevenue, AdminStats, Token,
    AdminDirTeacher, AdminInstituteRow, AdminFreelancerRow, PhoneAlertsSet, PhoneAlertsOut,
    AdminSubInfo, AdminStudentFees,
)
from ..auth import verify_password, create_access_token, get_current_platform_admin
from ..services.access import access_for_subscription
from ..timeutil import month_start_utc, utcnow
from ..ratelimit import rate_limit
from ..services import lockout

router = APIRouter(prefix="/admin", tags=["admin"])

_login_limit = [Depends(rate_limit("login", "rate_limit_login_per_min"))]


@router.post("/login", response_model=Token, dependencies=_login_limit)
def admin_login(payload: AdminLogin, db: Session = Depends(get_db)):
    lockout.begin_attempt(db, lockout.ADMIN_LOGIN, payload.phone)  # counted BEFORE the check, per phone
    admin = db.query(PlatformAdmin).filter(PlatformAdmin.phone == payload.phone).first()
    if not admin or not verify_password(payload.password, admin.hashed_password):
        lockout.record_failure(db, lockout.ADMIN_LOGIN, payload.phone)
        raise HTTPException(status_code=401, detail="Wrong phone number or password")
    lockout.clear(db, lockout.ADMIN_LOGIN, payload.phone)
    return Token(access_token=create_access_token(admin.id, role="platform_admin"))


# ---------- dashboard API ----------
_STATUS_FILTERS = ("all", "active", "grace", "banned", "trial")


def _is_live_trial(sub: Subscription, now: datetime) -> bool:
    return sub.status == "trialing" and sub.current_period_end is not None and sub.current_period_end > now


def _is_paying(sub: Subscription) -> bool:
    """A paid plan (not free, not a trial). Headline paying_accounts = rows with this AND access active/grace."""
    return sub.plan != "free" and sub.status in ("active", "past_due", "cancelled")


def _row(sub: Subscription, name: str, phone: str, kind: str, now: datetime) -> dict:
    a = access_for_subscription(sub, now)
    return {
        "subscription_id": sub.id, "kind": kind, "name": name, "phone": phone,
        "plan": sub.plan, "status": sub.status, "is_paying": _is_paying(sub), "access_state": a.state, "access_reason": a.reason,
        "current_period_end": sub.current_period_end, "ban_at": a.ban_at,
        "admin_banned": bool(sub.admin_banned), "admin_ban_reason": sub.admin_ban_reason,
    }


def _account_rows(db: Session, now: datetime) -> list:
    rows = []
    for sub, inst in (db.query(Subscription, Institute).join(Institute, Subscription.institute_id == Institute.id)):
        rows.append((sub, _row(sub, inst.name, inst.owner_phone, "institute", now)))
    for sub, t in (db.query(Subscription, Teacher).join(Teacher, Subscription.teacher_id == Teacher.id)):
        rows.append((sub, _row(sub, t.name, t.phone, "teacher", now)))
    rows.sort(key=lambda r: (r[0].created_at or datetime.min, r[0].id), reverse=True)
    return rows


def _account_out(db: Session, sub: Subscription, now: datetime) -> dict:
    if sub.institute_id:
        inst = db.query(Institute).filter(Institute.id == sub.institute_id).one()
        return _row(sub, inst.name, inst.owner_phone, "institute", now)
    t = db.query(Teacher).filter(Teacher.id == sub.teacher_id).one()
    return _row(sub, t.name, t.phone, "teacher", now)


def _money(db: Session, *conds) -> AdminMoney:
    base, gst = db.query(func.coalesce(func.sum(Invoice.base_paise), 0),
                         func.coalesce(func.sum(Invoice.gst_paise), 0)).filter(*conds).one()
    return AdminMoney(base_paise=int(base), gst_paise=int(gst))


@router.get("/stats", response_model=AdminStats)
def admin_stats(db: Session = Depends(get_db), _admin: PlatformAdmin = Depends(get_current_platform_admin)):
    now = utcnow()
    week_ago = now - timedelta(days=7)
    paying = sum(1 for sub in db.query(Subscription)
                 if _is_paying(sub) and access_for_subscription(sub, now).state in ("active", "grace"))
    count = lambda col, *c: db.query(func.count(col)).filter(*c).scalar() or 0
    total_users = (count(Teacher.id) + count(Institute.id) + count(Student.id)
                   + count(Student.id, Student.parent_pin_hash.isnot(None)))
    gained = (count(Teacher.id, Teacher.created_at >= week_ago) + count(Institute.id, Institute.created_at >= week_ago)
              + count(Student.id, Student.created_at >= week_ago))
    return AdminStats(
        paying_accounts=paying, total_users=total_users, users_gained_week=gained,
        revenue=AdminRevenue(total=_money(db), week=_money(db, Invoice.issued_at >= week_ago),
                             month=_money(db, Invoice.issued_at >= month_start_utc(now))),
    )


@router.get("/accounts", response_model=List[AdminAccount])
def admin_accounts(status: str = "all", db: Session = Depends(get_db),
                   _admin: PlatformAdmin = Depends(get_current_platform_admin)):
    if status not in _STATUS_FILTERS:
        raise HTTPException(status_code=422, detail=f"status must be one of {', '.join(_STATUS_FILTERS)}")
    now = utcnow()
    out = []
    for sub, row in _account_rows(db, now):
        trial = _is_live_trial(sub, now)
        if status == "trial":
            ok = trial
        elif status == "all":
            ok = True
        else:
            ok = row["access_state"] == status and not trial
        if ok:
            out.append(row)
    return out


def _locked_sub(db: Session, subscription_id: str) -> Subscription:
    sub = db.query(Subscription).filter(Subscription.id == subscription_id).with_for_update().first()
    if sub is None:
        raise HTTPException(status_code=404, detail="Account not found")
    return sub


def _audit(db: Session, admin: PlatformAdmin, action: str, sub: Subscription, old: str, new: str, note):
    db.add(AdminAuditLog(admin_id=admin.id, action=action, subscription_id=sub.id,
                         old_value=old, new_value=new, note=note))


@router.post("/accounts/{subscription_id}/extend-grace", response_model=AdminAccount)
def admin_extend_grace(subscription_id: str, payload: AdminExtendGrace, db: Session = Depends(get_db),
                       admin: PlatformAdmin = Depends(get_current_platform_admin)):
    sub = _locked_sub(db, subscription_id)
    now = utcnow()
    a = access_for_subscription(sub, now)
    if sub.admin_banned:
        raise HTTPException(status_code=400, detail="This account is banned manually; lift the ban first")
    if a.state == "active":
        raise HTTPException(status_code=400, detail="This account is still active; there is no grace to extend")
    if payload.until <= now or (a.ban_at is not None and payload.until <= a.ban_at):
        raise HTTPException(status_code=400, detail="The new date must be in the future and after the current ban date")
    old = a.ban_at.isoformat() if a.ban_at else None
    sub.grace_until = payload.until
    _audit(db, admin, "extend_grace", sub, old, payload.until.isoformat(), payload.note)
    db.commit()
    return _account_out(db, sub, utcnow())


# Any account (subscription id) may be banned, trial or free tier included; ids are subscriptions, so
# students, parents and teachers inside an institute can never be targeted.
@router.post("/accounts/{subscription_id}/ban", response_model=AdminAccount)
def admin_ban(subscription_id: str, payload: AdminBan, db: Session = Depends(get_db),
              admin: PlatformAdmin = Depends(get_current_platform_admin)):
    sub = _locked_sub(db, subscription_id)
    if sub.admin_banned:
        raise HTTPException(status_code=400, detail="This account is already banned")
    sub.admin_banned = True
    sub.admin_ban_reason = payload.reason
    sub.admin_banned_at = utcnow()
    _audit(db, admin, "ban", sub, "not_banned", "banned", payload.reason)
    db.commit()
    return _account_out(db, sub, utcnow())


@router.post("/accounts/{subscription_id}/lift-ban", response_model=AdminAccount)
def admin_lift_ban(subscription_id: str, db: Session = Depends(get_db),
                   admin: PlatformAdmin = Depends(get_current_platform_admin)):
    sub = _locked_sub(db, subscription_id)
    if not sub.admin_banned:
        raise HTTPException(status_code=400, detail="This account is not banned manually")
    reason = sub.admin_ban_reason
    sub.admin_banned = False
    sub.admin_ban_reason = None
    sub.admin_banned_at = None
    _audit(db, admin, "lift_ban", sub, "banned", "not_banned", reason)
    db.commit()
    return _account_out(db, sub, utcnow())


# ---------- roles plan step 4: read-only directory ----------
# Counts are SQL COUNT/GROUP BY, never loaded rows. Institute students = Student.institute_id;
# freelancer students = Student.teacher_id with institute_id IS NULL (see scoping.owner_scope).
def _like(q: str) -> str:
    return "%" + q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def _paise(rupees) -> int:
    return int(round(float(rupees or 0) * 100))


def _money_blocks(db: Session, ids: list, institutes: bool):
    """C11: for the accounts on one directory page (ids = institute ids, or freelance teacher ids) return
    (subscriptions, invoice totals, student-fee totals), each a dict keyed by account id. Everything is
    one grouped SQL query per block, so the query count does not depend on how many students or fees exist.
    Institutes group students by institute_id; freelancers by teacher_id AND institute_id IS NULL, so a
    student never counts for both."""
    now = utcnow()
    sub_col = Subscription.institute_id if institutes else Subscription.teacher_id
    subs = {getattr(sub, "institute_id" if institutes else "teacher_id"): sub
            for sub in db.query(Subscription).filter(sub_col.in_(ids))}
    inv = {k: AdminMoney(base_paise=int(b), gst_paise=int(g)) for k, b, g in
           db.query(sub_col, func.coalesce(func.sum(Invoice.base_paise), 0), func.coalesce(func.sum(Invoice.gst_paise), 0))
           .join(Invoice, Invoice.subscription_id == Subscription.id).filter(sub_col.in_(ids)).group_by(sub_col)}
    key = Student.institute_id if institutes else Student.teacher_id
    in_scope = [key.in_(ids)] + ([] if institutes else [Student.institute_id.is_(None)])
    unpaid = FeeRecord.is_paid.isnot(True)
    paid_so_far = func.coalesce(FeeRecord.amount_paid, 0)
    fees: dict = {}
    for k, billed, owed, n_unpaid, n_overdue in (
        db.query(key,
                 func.coalesce(func.sum(FeeRecord.amount_due), 0),
                 func.coalesce(func.sum(case((and_(unpaid, FeeRecord.amount_due > paid_so_far), FeeRecord.amount_due - paid_so_far), else_=0)), 0),
                 func.coalesce(func.sum(case((unpaid, 1), else_=0)), 0),
                 func.coalesce(func.sum(case((and_(unpaid, FeeRecord.due_date < now), 1), else_=0)), 0))
        .join(FeeRecord, FeeRecord.student_id == Student.id).filter(*in_scope).group_by(key)
    ):
        fees[k] = AdminStudentFees(billed_paise=_paise(billed), outstanding_paise=_paise(owed),
                                   unpaid_count=int(n_unpaid), overdue_count=int(n_overdue))
    for k, got in (
        db.query(key, func.coalesce(func.sum(FeePayment.amount_paise - FeePayment.refunded_paise), 0))
        .join(FeeRecord, FeeRecord.id == FeePayment.fee_record_id).join(Student, Student.id == FeeRecord.student_id)
        .filter(FeePayment.status == "paid", *in_scope).group_by(key)
    ):
        fees.setdefault(k, AdminStudentFees()).collected_paise = int(got)
    return subs, inv, fees


def _sub_info(sub, now):
    if sub is None:
        return None
    return AdminSubInfo(
        subscription_id=sub.id, plan=sub.plan, billing_cycle=sub.billing_cycle, status=sub.status,
        access_state=access_for_subscription(sub, now).state, current_period_end=sub.current_period_end,
        cancel_at_period_end=bool(sub.cancel_at_period_end), admin_banned=bool(sub.admin_banned))


@router.get("/institutes", response_model=List[AdminInstituteRow])
def admin_institutes(
    q: str = "", limit: int = Query(default=100, ge=1, le=500), offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db), _admin: PlatformAdmin = Depends(get_current_platform_admin),
):
    query = db.query(Institute)
    if q.strip():
        pat = _like(q)
        query = query.filter(Institute.name.ilike(pat, escape="\\") | Institute.owner_phone.like(pat, escape="\\"))
    insts = query.order_by(Institute.name, Institute.id).limit(limit).offset(offset).all()
    ids = [i.id for i in insts]
    if not ids:
        return []
    students = dict(db.query(Student.institute_id, func.count(Student.id))
                    .filter(Student.institute_id.in_(ids)).group_by(Student.institute_id).all())
    batches: dict = {}
    for tid, bname in (db.query(TeacherBatchAssignment.teacher_id, Batch.name)
                       .join(Batch, Batch.id == TeacherBatchAssignment.batch_id)
                       .join(Teacher, Teacher.id == TeacherBatchAssignment.teacher_id)
                       .filter(Teacher.institute_id.in_(ids)).order_by(Batch.name)):
        batches.setdefault(tid, []).append(bname)
    by_inst: dict = {}
    for t in (db.query(Teacher.id, Teacher.name, Teacher.phone, Teacher.institute_id)
              .filter(Teacher.institute_id.in_(ids)).order_by(Teacher.name, Teacher.id)):
        by_inst.setdefault(t.institute_id, []).append(
            AdminDirTeacher(id=t.id, name=t.name, phone=t.phone, batches=batches.get(t.id, [])))
    subs, inv, fees = _money_blocks(db, ids, institutes=True)
    now = utcnow()
    return [AdminInstituteRow(
        id=i.id, name=i.name, owner_phone=i.owner_phone, student_count=int(students.get(i.id, 0)),
        teacher_count=len(by_inst.get(i.id, [])), teachers=by_inst.get(i.id, []),
        phone_alerts_enabled=bool(i.phone_alerts_enabled), subscription=_sub_info(subs.get(i.id), now),
        paid_to_wandor=inv.get(i.id, AdminMoney(base_paise=0, gst_paise=0)),
        student_fees=fees.get(i.id, AdminStudentFees())) for i in insts]


@router.get("/freelance-teachers", response_model=List[AdminFreelancerRow])
def admin_freelance_teachers(
    q: str = "", limit: int = Query(default=100, ge=1, le=500), offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db), _admin: PlatformAdmin = Depends(get_current_platform_admin),
):
    query = (db.query(Teacher.id, Teacher.name, Teacher.phone, func.count(Student.id), Teacher.phone_alerts_enabled)
             .outerjoin(Student, and_(Student.teacher_id == Teacher.id, Student.institute_id.is_(None)))
             .filter(Teacher.institute_id.is_(None)))
    if q.strip():
        pat = _like(q)
        query = query.filter(Teacher.name.ilike(pat, escape="\\") | Teacher.phone.like(pat, escape="\\"))
    rows = (query.group_by(Teacher.id, Teacher.name, Teacher.phone, Teacher.phone_alerts_enabled)
            .order_by(Teacher.name, Teacher.id).limit(limit).offset(offset).all())
    ids = [r[0] for r in rows]
    subs, inv, fees = _money_blocks(db, ids, institutes=False) if ids else ({}, {}, {})
    now = utcnow()
    return [AdminFreelancerRow(id=i, name=n, phone=p, student_count=int(c), phone_alerts_enabled=bool(pa),
                               subscription=_sub_info(subs.get(i), now),
                               paid_to_wandor=inv.get(i, AdminMoney(base_paise=0, gst_paise=0)),
                               student_fees=fees.get(i, AdminStudentFees()))
            for i, n, p, c, pa in rows]


# ---------- B6: the phone-alert switch (WhatsApp/SMS costs money, so only the platform admin flips it) ----------
@router.post("/institutes/{institute_id}/phone-alerts", response_model=PhoneAlertsOut)
def admin_set_institute_phone_alerts(institute_id: str, payload: PhoneAlertsSet, db: Session = Depends(get_db),
                                     _admin: PlatformAdmin = Depends(get_current_platform_admin)):
    inst = db.get(Institute, institute_id)
    if inst is None:
        raise HTTPException(status_code=404, detail="Institute not found")
    inst.phone_alerts_enabled = payload.enabled
    db.commit()
    return PhoneAlertsOut(id=inst.id, phone_alerts_enabled=inst.phone_alerts_enabled)


@router.post("/freelance-teachers/{teacher_id}/phone-alerts", response_model=PhoneAlertsOut)
def admin_set_freelancer_phone_alerts(teacher_id: str, payload: PhoneAlertsSet, db: Session = Depends(get_db),
                                      _admin: PlatformAdmin = Depends(get_current_platform_admin)):
    t = db.query(Teacher).filter(Teacher.id == teacher_id, Teacher.institute_id.is_(None)).first()
    if t is None:
        raise HTTPException(status_code=404, detail="Teacher not found")
    t.phone_alerts_enabled = payload.enabled
    db.commit()
    return PhoneAlertsOut(id=t.id, phone_alerts_enabled=t.phone_alerts_enabled)
