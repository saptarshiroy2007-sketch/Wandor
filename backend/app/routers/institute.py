from datetime import date, datetime, timedelta, timezone
from typing import List, Optional
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy import func, and_, or_, exists, case
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import (
    Institute, Teacher, Student, TeacherBatchAssignment, Batch, ClassSession, ClassStatus,
    FeeRecord, FeePayment, AttendanceRecord, TestAttempt, Announcement, ParentRequest, Test, Question,
)
from ..schemas import (
    BatchCreate, BatchRename,
    InstituteOut, InstituteUpdate, TeacherCreate, TeacherOut, BatchAssignmentSet,
    StudentCreate, StudentOut, BatchOut, _profile_completion_pct,
    TeacherActivity, TeacherActivityOut, AdminParentRequestOut, AdminParentRequestPage, ParentRequestUpdate,
    AnnouncementCreate, AnnouncementOut, PhoneAlertsState, InstituteStudentUpdate, SetStudentPassword, SetParentPin,
    TestAttemptOut, AttendanceSummary,
    InstituteOverview, OverviewClass, OverviewMonth, OverviewBatch, OverviewActivity,
    ClassCancel, ClassReschedule, InstituteClassCreate, InstituteClassRow, ClassAttendanceStudent, InstituteClassAttendance, InstituteTestRow,
)
from ..auth import get_current_institute_admin, hash_password
from ..services import subscriptions as subs, events, batch_ops, inapp, lockout
from ..services.cleanup import detach_teacher, delete_student, delete_test
from . import classes as classes_router
from sqlalchemy.orm import object_session
from ..timeutil import to_local, utcnow, local_day_start_utc

router = APIRouter(prefix="/institute", tags=["institute"])


def _teacher_to_out(t: Teacher) -> TeacherOut:
    return TeacherOut(
        id=t.id, name=t.name, phone=t.phone,
        batches=[BatchOut(id=a.batch.id, name=a.batch.name) for a in t.batch_assignments],
    )


def _student_to_out(s: Student) -> StudentOut:
    return StudentOut(
        id=s.id, name=s.name, phone=s.phone, parent_phone=s.parent_phone,
        batch_id=s.batch_id, batch_name=s.batch.name if s.batch else None,
        has_login=s.hashed_password is not None,
        has_parent_login=s.parent_pin_hash is not None,
    )


def _validate_institute_batch_ids(institute: Institute, batch_ids: list[str], db: Session) -> None:
    """Every batch_id an admin assigns a teacher to (or a student into) has to
    actually belong to THIS institute - otherwise an admin could point at some other
    institute's/teacher's batch just by guessing an id."""
    if not batch_ids:
        return
    found = db.query(Batch.id).filter(Batch.institute_id == institute.id, Batch.id.in_(batch_ids)).all()
    found_ids = {b_id for (b_id,) in found}
    missing = [b for b in batch_ids if b not in found_ids]
    if missing:
        raise HTTPException(status_code=404, detail=f"Batch(es) not found in your institute: {missing}")


def _institute_to_out(institute: Institute) -> InstituteOut:
    return InstituteOut(
        id=institute.id, name=institute.name, owner_phone=institute.owner_phone,
        plan=(subs.plan_for_owner(object_session(institute), subs.owner_for_institute(institute))
              if object_session(institute) is not None else institute.plan),
        created_at=institute.created_at,
        bio=institute.bio, photo_url=institute.photo_url, email=institute.email,
        profile_completion_pct=_profile_completion_pct(institute.bio, institute.photo_url, institute.email),
    )


@router.get("/me", response_model=InstituteOut)
def get_institute(institute: Institute = Depends(get_current_institute_admin)):
    return _institute_to_out(institute)


@router.patch("/me", response_model=InstituteOut)
def update_institute(
    payload: InstituteUpdate,
    db: Session = Depends(get_db),
    institute: Institute = Depends(get_current_institute_admin),
):
    """Name plus the new My Profile fields (bio/email) - plan is a billing concern,
    not self-serve yet."""
    institute.name = payload.name
    if payload.bio is not None:
        institute.bio = payload.bio
    if payload.email is not None:
        institute.email = payload.email
    db.commit()
    db.refresh(institute)
    return _institute_to_out(institute)


@router.get("/teachers", response_model=List[TeacherOut])
def list_teachers(
    db: Session = Depends(get_db),
    institute: Institute = Depends(get_current_institute_admin),
):
    teachers = db.query(Teacher).filter(Teacher.institute_id == institute.id).all()
    return [_teacher_to_out(t) for t in teachers]


@router.post("/teachers", response_model=TeacherOut)
def create_teacher(
    payload: TeacherCreate,
    db: Session = Depends(get_db),
    institute: Institute = Depends(get_current_institute_admin),
):
    """Creates an institute teacher, limited to payload.batch_ids (they see nothing else)."""
    existing = db.query(Teacher).filter(Teacher.phone == payload.phone).first()
    if existing:
        if existing.institute_id is None:
            # Reconciliation case (HANDOFF item 5): this phone belongs to an
            # independent teacher's existing account, not a duplicate signup. The
            # admin can't just absorb someone else's account by knowing their phone
            # number - the teacher has to consent by joining from their own login,
            # via POST /auth/teacher/join-institute, using this institute's own
            # credentials as proof of authorization.
            raise HTTPException(
                status_code=409,
                detail="This phone number already has an independent teacher account. "
                       "Ask them to log in and use 'Join institute' with your institute's "
                       "phone and password instead - they can't be added directly.",
            )
        raise HTTPException(status_code=400, detail="A teacher with this phone already exists")

    _validate_institute_batch_ids(institute, payload.batch_ids, db)

    subs.assert_can_add_teacher(db, subs.owner_for_institute(institute))

    teacher = Teacher(
        institute_id=institute.id,
        name=payload.name,
        phone=payload.phone,
        hashed_password=hash_password(payload.password),
    )
    db.add(teacher)
    db.flush()  # get teacher.id before adding batch assignments

    for batch_id in dict.fromkeys(payload.batch_ids):  # dedupe, keep order
        db.add(TeacherBatchAssignment(teacher_id=teacher.id, batch_id=batch_id))

    db.commit()
    db.refresh(teacher)
    return _teacher_to_out(teacher)


@router.put("/teachers/{teacher_id}/batches", response_model=TeacherOut)
def set_teacher_batches(
    teacher_id: str,
    payload: BatchAssignmentSet,
    db: Session = Depends(get_db),
    institute: Institute = Depends(get_current_institute_admin),
):
    """Full replacement of a teacher's assigned batches. Takes effect immediately: the
    teacher sees only these batches everywhere (see scoping.teacher_scope)."""
    teacher = db.query(Teacher).filter(
        Teacher.id == teacher_id, Teacher.institute_id == institute.id
    ).first()
    if not teacher:
        raise HTTPException(status_code=404, detail="Teacher not found")

    _validate_institute_batch_ids(institute, payload.batch_ids, db)

    db.query(TeacherBatchAssignment).filter(TeacherBatchAssignment.teacher_id == teacher.id).delete()
    for batch_id in dict.fromkeys(payload.batch_ids):
        db.add(TeacherBatchAssignment(teacher_id=teacher.id, batch_id=batch_id))
    db.commit()
    db.refresh(teacher)
    return _teacher_to_out(teacher)


@router.delete("/teachers/{teacher_id}")
def delete_teacher(
    teacher_id: str,
    db: Session = Depends(get_db),
    institute: Institute = Depends(get_current_institute_admin),
):
    teacher = db.query(Teacher).filter(
        Teacher.id == teacher_id, Teacher.institute_id == institute.id
    ).first()
    if not teacher:
        raise HTTPException(status_code=404, detail="Teacher not found")

    detach_teacher(db, teacher)  # keeps their batches/students/tests/classes
    db.commit()
    return {"status": "deleted"}


# ---------- Institute-admin adding students directly ----------
# Unlike a non-owner teacher (see routers/students.py), the institute admin is never
# batch-scoped - they can add a student to any batch in their own institute.
@router.get("/students", response_model=List[StudentOut])
def list_institute_students(
    batch_id: str | None = None,
    db: Session = Depends(get_db),
    institute: Institute = Depends(get_current_institute_admin),
):
    q = db.query(Student).filter(Student.institute_id == institute.id)
    if batch_id:
        q = q.filter(Student.batch_id == batch_id)
    return [_student_to_out(s) for s in q.all()]


@router.post("/students", response_model=StudentOut)
def create_institute_student(
    payload: StudentCreate,
    db: Session = Depends(get_db),
    institute: Institute = Depends(get_current_institute_admin),
):
    if payload.batch_id:
        _validate_institute_batch_ids(institute, [payload.batch_id], db)

    existing = db.query(Student).filter(
        Student.institute_id == institute.id, Student.phone == payload.phone
    ).first()
    if existing:
        raise HTTPException(status_code=400, detail="A student with this phone already exists at your institute")

    subs.assert_can_add_students(db, subs.owner_for_institute(institute))

    student = Student(
        institute_id=institute.id,
        name=payload.name,
        phone=payload.phone,
        parent_phone=payload.parent_phone,
        batch_id=payload.batch_id,
        hashed_password=hash_password(payload.password),
    )
    db.add(student)
    db.commit()
    db.refresh(student)
    return _student_to_out(student)


# ---------- Institute-admin batches ----------
# The owner had no way to create a batch (only a teacher could), so a brand-new institute
# couldn't assign anyone to anything. Batches created here belong to the institute with no
# individual teacher attached.
@router.get("/batches", response_model=List[BatchOut])
def list_institute_batches(
    db: Session = Depends(get_db),
    institute: Institute = Depends(get_current_institute_admin),
):
    return db.query(Batch).filter(Batch.institute_id == institute.id).order_by(Batch.name).all()


@router.post("/batches", response_model=BatchOut)
def create_institute_batch(
    payload: BatchCreate,
    db: Session = Depends(get_db),
    institute: Institute = Depends(get_current_institute_admin),
):
    existing = db.query(Batch).filter(Batch.institute_id == institute.id, Batch.name.ilike(payload.name)).first()
    if existing:
        raise HTTPException(status_code=400, detail=f'A batch named "{existing.name}" already exists')
    batch = Batch(institute_id=institute.id, teacher_id=None, name=payload.name)
    db.add(batch)
    db.commit()
    db.refresh(batch)
    return batch


def _institute_batch(db: Session, institute: Institute, batch_id: str) -> Batch:
    batch = db.query(Batch).filter(Batch.id == batch_id, Batch.institute_id == institute.id).first()
    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found")
    return batch


@router.patch("/batches/{batch_id}", response_model=BatchOut)
def rename_institute_batch(
    batch_id: str,
    payload: BatchRename,
    db: Session = Depends(get_db),
    institute: Institute = Depends(get_current_institute_admin),
):
    batch = _institute_batch(db, institute, batch_id)
    return batch_ops.rename_batch(db, batch, payload.name, Batch.institute_id == institute.id)


@router.delete("/batches/{batch_id}")
def delete_institute_batch(
    batch_id: str,
    db: Session = Depends(get_db),
    institute: Institute = Depends(get_current_institute_admin),
):
    """Same rules as a freelancer's batch delete (services/batch_ops.delete_batch): blocked while
    classes use it; students/tests go back to "no batch"; teacher grants and batch-only notices go."""
    batch_ops.delete_batch(db, _institute_batch(db, institute, batch_id))
    return {"status": "deleted"}


@router.delete("/students/{student_id}")
def delete_institute_student(
    student_id: str,
    db: Session = Depends(get_db),
    institute: Institute = Depends(get_current_institute_admin),
):
    student = db.query(Student).filter(Student.id == student_id, Student.institute_id == institute.id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")
    delete_student(db, student)
    db.commit()
    return {"status": "deleted"}


def _month_keys(months: int) -> list[tuple[int, int]]:
    now = to_local(utcnow())
    y, m, keys = now.year, now.month, []
    for _ in range(months):
        keys.append((y, m))
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    keys.reverse()
    return keys


@router.get("/overview", response_model=InstituteOverview)
def institute_overview(
    db: Session = Depends(get_db),
    institute: Institute = Depends(get_current_institute_admin),
):
    """Everything the institute dashboard home shows, in one call. Every figure is computed from
    real rows scoped to THIS institute; nothing is estimated. Months with no data stay None so the
    UI shows a gap instead of a made-up number."""
    iid = institute.id
    now = utcnow()

    students = db.query(func.count(Student.id)).filter(Student.institute_id == iid).scalar() or 0
    teachers = db.query(func.count(Teacher.id)).filter(Teacher.institute_id == iid).scalar() or 0
    batches = db.query(func.count(Batch.id)).filter(Batch.institute_id == iid).scalar() or 0

    # Fees. Collected = money actually received (paid ledger rows) minus refunds, since 1 Jan in the
    # display time zone. Pending = what is still owed on unpaid fee records.
    year_start_utc = to_local(now).replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc).replace(tzinfo=None)
    paid_rows = (
        db.query(FeePayment.amount_paise, FeePayment.refunded_paise)
        .join(FeeRecord, FeeRecord.id == FeePayment.fee_record_id)
        .join(Student, Student.id == FeeRecord.student_id)
        .filter(Student.institute_id == iid, FeePayment.status == "paid", FeePayment.paid_at >= year_start_utc)
        .all()
    )
    collected = sum(a - (r or 0) for a, r in paid_rows)
    open_fees = (
        db.query(FeeRecord)
        .join(Student, Student.id == FeeRecord.student_id)
        .filter(Student.institute_id == iid, FeeRecord.is_paid.is_(False))
        .all()
    )
    pending = sum(max(0, round((f.amount_due - (f.amount_paid or 0)) * 100)) for f in open_fees)
    overdue = sum(1 for f in open_fees if f.due_date and f.due_date < now)

    # Next classes: anything running now or starting later, soonest first.
    up = (
        db.query(ClassSession)
        .filter(ClassSession.institute_id == iid, ClassSession.status == ClassStatus.scheduled, ClassSession.end_time >= now)
        .order_by(ClassSession.start_time)
        .limit(4)
        .all()
    )
    upcoming = [
        OverviewClass(
            id=c.id, batch_name=c.batch.name if c.batch else "", subject=c.subject,
            start_time=c.start_time, end_time=c.end_time, is_live=c.start_time <= now <= c.end_time,
        )
        for c in up
    ]

    # Six-month trend: attendance % (present incl. late / marked, cancelled classes excluded) and the
    # average graded test score %, both bucketed by calendar month in the display time zone.
    keys = _month_keys(6)
    att = {k: [0, 0] for k in keys}  # present, total
    rows = (
        db.query(AttendanceRecord.present, ClassSession.start_time)
        .join(ClassSession, ClassSession.id == AttendanceRecord.class_session_id)
        .filter(AttendanceRecord.institute_id == iid, ClassSession.status != ClassStatus.cancelled)
        .all()
    )
    for present, start in rows:
        loc = to_local(start)
        b = att.get((loc.year, loc.month))
        if b is not None:
            b[0] += 1 if present else 0
            b[1] += 1
    sc = {k: [0.0, 0] for k in keys}  # sum of pct, count
    attempts = (
        db.query(TestAttempt.score, TestAttempt.max_score, TestAttempt.submitted_at)
        .join(Student, Student.id == TestAttempt.student_id)
        .filter(Student.institute_id == iid, TestAttempt.submitted_at.isnot(None),
                TestAttempt.score.isnot(None), TestAttempt.max_score > 0)
        .all()
    )
    for score, mx, sub in attempts:
        loc = to_local(sub)
        b = sc.get((loc.year, loc.month))
        if b is not None:
            b[0] += 100.0 * score / mx
            b[1] += 1
    trend = [
        OverviewMonth(
            month=f"{y}-{m:02d}",
            attendance_pct=round(100.0 * att[(y, m)][0] / att[(y, m)][1], 1) if att[(y, m)][1] else None,
            test_avg_pct=round(sc[(y, m)][0] / sc[(y, m)][1], 1) if sc[(y, m)][1] else None,
        )
        for (y, m) in keys
    ]

    # Students per batch (largest first, top 5) plus the ones with no batch.
    per = (
        db.query(Batch.name, func.count(Student.id))
        .outerjoin(Student, Student.batch_id == Batch.id)
        .filter(Batch.institute_id == iid)
        .group_by(Batch.id, Batch.name)
        .order_by(func.count(Student.id).desc(), Batch.name)
        .limit(5)
        .all()
    )
    unassigned = db.query(func.count(Student.id)).filter(Student.institute_id == iid, Student.batch_id.is_(None)).scalar() or 0

    # Recent activity: new students, money received, notices posted, attendance marked.
    act: list[tuple[datetime, str, str]] = []
    for s in db.query(Student).filter(Student.institute_id == iid, Student.created_at.isnot(None)).order_by(Student.created_at.desc()).limit(3):
        act.append((s.created_at, "student", f"New student enrolled: {s.name}"))
    pays = (
        db.query(FeePayment, Student.name)
        .join(FeeRecord, FeeRecord.id == FeePayment.fee_record_id)
        .join(Student, Student.id == FeeRecord.student_id)
        .filter(Student.institute_id == iid, FeePayment.status == "paid", FeePayment.paid_at.isnot(None))
        .order_by(FeePayment.paid_at.desc()).limit(3).all()
    )
    for p, name in pays:
        act.append((p.paid_at, "fee", f"Fee received: Rs {p.amount_paise / 100:,.0f} from {name} ({'online' if p.mode == 'online' else 'recorded by hand'})"))
    for a in db.query(Announcement).filter(Announcement.institute_id == iid).order_by(Announcement.created_at.desc()).limit(3):
        act.append((a.created_at, "notice", f"Notice published: {a.title}"))
    marked = (
        db.query(ClassSession.subject, Batch.name, func.max(AttendanceRecord.marked_at))
        .join(AttendanceRecord, AttendanceRecord.class_session_id == ClassSession.id)
        .join(Batch, Batch.id == ClassSession.batch_id)
        .filter(ClassSession.institute_id == iid)
        .group_by(ClassSession.id, ClassSession.subject, Batch.name)
        .order_by(func.max(AttendanceRecord.marked_at).desc()).limit(3).all()
    )
    for subj, bname, at in marked:
        if at:
            act.append((at, "attendance", f"Attendance updated for {bname} ({subj})"))
    act.sort(key=lambda x: x[0], reverse=True)

    return InstituteOverview(
        students=students, teachers=teachers, batches=batches,
        fees_collected_ytd_paise=collected, fees_pending_paise=pending, overdue_fees=overdue,
        upcoming_classes=upcoming, trend=trend,
        batch_breakdown=[OverviewBatch(name=n, students=c) for n, c in per],
        unassigned_students=unassigned,
        recent_activity=[OverviewActivity(kind=k, text=t, at=at) for at, k, t in act[:6]],
    )


# ---------------- roles plan step 3: oversight ----------------
@router.get("/teachers/activity", response_model=TeacherActivityOut)
def teachers_activity(
    days: int = Query(default=30, ge=1, le=365),
    db: Session = Depends(get_db),
    institute: Institute = Depends(get_current_institute_admin),
):
    """What each of THIS institute's teachers did in the last `days` days. One GROUP BY query per
    metric (never per teacher), every one filtered by institute_id."""
    iid, now = institute.id, utcnow()
    since = now - timedelta(days=days)
    teachers = db.query(Teacher).filter(Teacher.institute_id == iid).order_by(Teacher.name, Teacher.id).all()
    out = {t.id: TeacherActivity(id=t.id, name=t.name, phone=t.phone, batches=[
        BatchOut(id=a.batch.id, name=a.batch.name) for a in t.batch_assignments]) for t in teachers}

    C = ClassSession
    cancelled = C.status == ClassStatus.cancelled
    taught = and_(~cancelled, C.end_time <= now, C.end_time >= since)
    marked = exists().where(AttendanceRecord.class_session_id == C.id)
    for tid, n_taught, n_cancel, n_up, n_unmarked in db.query(
        C.teacher_id,
        func.sum(case((taught, 1), else_=0)),
        func.sum(case((and_(cancelled, C.start_time >= since), 1), else_=0)),
        func.sum(case((and_(~cancelled, C.end_time > now), 1), else_=0)),
        func.sum(case((and_(taught, ~marked), 1), else_=0)),
    ).filter(C.institute_id == iid, C.teacher_id.isnot(None)).group_by(C.teacher_id):
        if tid in out:
            out[tid].classes_taught, out[tid].classes_cancelled = int(n_taught or 0), int(n_cancel or 0)
            out[tid].classes_upcoming, out[tid].classes_unmarked = int(n_up or 0), int(n_unmarked or 0)

    A = AttendanceRecord
    for tid, sessions, marks in db.query(
        A.marked_by_teacher_id, func.count(func.distinct(A.class_session_id)), func.count(A.id),
    ).filter(A.institute_id == iid, A.marked_by_teacher_id.isnot(None), A.marked_at >= since
             ).group_by(A.marked_by_teacher_id):
        if tid in out:
            out[tid].attendance_sessions_marked, out[tid].attendance_marks = int(sessions), int(marks)

    for tid, n in db.query(Test.teacher_id, func.count(Test.id)).filter(
            Test.institute_id == iid, Test.teacher_id.isnot(None)).group_by(Test.teacher_id):
        if tid in out:
            out[tid].tests_created = int(n)

    R = ParentRequest
    for tid, n in db.query(R.replied_by_teacher_id, func.count(R.id)).filter(
            R.institute_id == iid, R.replied_by_teacher_id.isnot(None), R.replied_at >= since
            ).group_by(R.replied_by_teacher_id):
        if tid in out:
            out[tid].parent_replies = int(n)
    return TeacherActivityOut(days=days, teachers=list(out.values()))


def _admin_request_out(db: Session, r: ParentRequest, staff: dict) -> AdminParentRequestOut:
    s = r.student
    names = staff.get(s.batch_id, []) if s is not None and s.batch_id else []
    if r.replied_by_teacher_id:
        t = db.get(Teacher, r.replied_by_teacher_id)
        by = t.name if t else "Teacher"
    else:
        by = None  # an admin reply carries no name (owner decision)
    return AdminParentRequestOut(
        id=r.id, kind=r.kind, subject=r.subject, body=r.body, preferred_time=r.preferred_time,
        status=r.status, reply=r.reply, replied_at=r.replied_at, created_at=r.created_at,
        student_id=r.student_id, student_name=s.name if s else "Student",
        batch_name=s.batch.name if s and s.batch else None,
        batch_teachers=names, unassigned=not names, replied_by=by,
    )


def _batch_staff(db: Session, iid: str) -> dict:
    staff: dict = {}
    for bid, name in (db.query(TeacherBatchAssignment.batch_id, Teacher.name)
                      .join(Teacher, Teacher.id == TeacherBatchAssignment.teacher_id)
                      .filter(Teacher.institute_id == iid).order_by(Teacher.name)):
        staff.setdefault(bid, []).append(name)
    return staff


@router.get("/parent-requests", response_model=AdminParentRequestPage)
def admin_parent_requests(
    status: Optional[str] = Query(default=None, pattern="^(new|seen|resolved|open)$"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    institute: Institute = Depends(get_current_institute_admin),
):
    """The institute admin's inbox: every parent request in the institute, whatever the batch,
    including batches nobody teaches. Newest first, paged (`total` follows the status filter)."""
    q = db.query(ParentRequest).filter(ParentRequest.institute_id == institute.id)
    if status == "open":
        q = q.filter(ParentRequest.status != "resolved")
    elif status:
        q = q.filter(ParentRequest.status == status)
    total = q.count()
    rows = q.order_by(ParentRequest.created_at.desc(), ParentRequest.id).limit(limit).offset(offset).all()
    staff = _batch_staff(db, institute.id)
    return AdminParentRequestPage(items=[_admin_request_out(db, r, staff) for r in rows],
                                  total=total, limit=limit, offset=offset)


@router.patch("/parent-requests/{request_id}", response_model=AdminParentRequestOut)
def admin_update_parent_request(
    request_id: str,
    payload: ParentRequestUpdate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    institute: Institute = Depends(get_current_institute_admin),
):
    r = db.query(ParentRequest).filter(ParentRequest.id == request_id,
                                       ParentRequest.institute_id == institute.id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Request not found")
    reply = (payload.reply or "").strip()
    if reply:
        r.reply, r.replied_at, r.replied_by_teacher_id = reply, utcnow(), None
        r.status = payload.status or "resolved"
        background_tasks.add_task(events.reply_sent, r.id, True)  # parent + the batch's teachers
    elif payload.status:
        r.status = payload.status
    else:
        raise HTTPException(status_code=400, detail="Nothing to update")
    db.commit()
    db.refresh(r)
    return _admin_request_out(db, r, _batch_staff(db, institute.id))


# ---------------- admin announcements (teachers are notified) ----------------
def _announcement_out(a: Announcement) -> AnnouncementOut:
    return AnnouncementOut(id=a.id, title=a.title, body=a.body, batch_id=a.batch_id,
                           batch_name=a.batch.name if a.batch else None, author_name=None,
                           from_admin=a.teacher_id is None, priority=a.priority or "normal", created_at=a.created_at)


@router.post("/announcements", response_model=AnnouncementOut)
def admin_post_announcement(
    payload: AnnouncementCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    institute: Institute = Depends(get_current_institute_admin),
):
    """Institute-wide (no batch) or one batch. Parents see it on their dashboard like a teacher's notice;
    the teachers concerned get a notification."""
    if payload.batch_id:
        _validate_institute_batch_ids(institute, [payload.batch_id], db)
    a = Announcement(institute_id=institute.id, teacher_id=None, batch_id=payload.batch_id or None,
                     title=payload.title, body=payload.body, priority=payload.priority)
    db.add(a)
    db.commit()
    db.refresh(a)
    inapp.announcement(db, a)  # students + parents; the teachers concerned are handled by the event below
    background_tasks.add_task(events.admin_announcement_posted, a.id)
    if a.priority == "important":
        background_tasks.add_task(events.important_notice_posted, a.id)  # phones too, if the switch is on
    return _announcement_out(a)


@router.get("/phone-alerts", response_model=PhoneAlertsState)
def institute_phone_alerts(institute: Institute = Depends(get_current_institute_admin)):
    """Read-only for the institute: whether IMPORTANT notices also go to phones. Only the platform admin changes it."""
    return PhoneAlertsState(enabled=bool(institute.phone_alerts_enabled))


@router.get("/announcements", response_model=List[AnnouncementOut])
def admin_list_announcements(db: Session = Depends(get_db), institute: Institute = Depends(get_current_institute_admin)):
    rows = (db.query(Announcement).filter(Announcement.institute_id == institute.id)
            .order_by(Announcement.created_at.desc()).limit(50).all())
    return [_announcement_out(a) for a in rows]


@router.delete("/announcements/{announcement_id}")
def admin_delete_announcement(announcement_id: str, db: Session = Depends(get_db),
                              institute: Institute = Depends(get_current_institute_admin)):
    a = db.query(Announcement).filter(Announcement.id == announcement_id, Announcement.institute_id == institute.id).first()
    if not a:
        raise HTTPException(status_code=404, detail="Announcement not found")
    db.delete(a)
    db.commit()
    return {"status": "deleted"}


# ---------- Institute admin: student upkeep (HANDOFF gap audit, flow A2) ----------
# The admin used to be able only to add and delete a student. A student added here (or one in a batch
# nobody teaches) could never get a parent login, a wrong batch/phone meant delete + re-add, and the
# admin could not see how a student was doing. Everything is scoped to THIS institute; another
# institute's student id is a 404, same as the delete route above.
def _institute_student(db: Session, institute: Institute, student_id: str) -> Student:
    student = db.query(Student).filter(Student.id == student_id, Student.institute_id == institute.id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")
    return student


@router.patch("/students/{student_id}", response_model=StudentOut)
def update_institute_student(
    student_id: str,
    payload: InstituteStudentUpdate,
    db: Session = Depends(get_db),
    institute: Institute = Depends(get_current_institute_admin),
):
    student = _institute_student(db, institute, student_id)
    sent = payload.model_fields_set
    if "name" in sent:
        if payload.name is None:
            raise HTTPException(status_code=422, detail="Name can't be empty")
        student.name = payload.name
    if "phone" in sent:
        if payload.phone is None:
            raise HTTPException(status_code=422, detail="Phone can't be empty")
        clash = db.query(Student.id).filter(
            Student.institute_id == institute.id, Student.phone == payload.phone, Student.id != student.id).first()
        if clash:
            raise HTTPException(status_code=400, detail="A student with this phone already exists at your institute")
        student.phone = payload.phone
    if "parent_phone" in sent:
        student.parent_phone = payload.parent_phone  # None clears it
    if "batch_id" in sent:
        if payload.batch_id:
            _validate_institute_batch_ids(institute, [payload.batch_id], db)
        student.batch_id = payload.batch_id or None
    db.commit()
    db.refresh(student)
    return _student_to_out(student)


@router.post("/students/{student_id}/set-password")
def institute_set_student_password(
    student_id: str, payload: SetStudentPassword, db: Session = Depends(get_db),
    institute: Institute = Depends(get_current_institute_admin),
):
    """Reset a student's login PIN (or activate login for one that has none)."""
    student = _institute_student(db, institute, student_id)
    student.hashed_password = hash_password(payload.password)
    lockout.clear_student(db, student.phone)  # a reset also lifts any wrong-guess lock
    db.commit()
    return {"status": "password updated"}


@router.post("/students/{student_id}/set-parent-pin")
def institute_set_parent_pin(
    student_id: str, payload: SetParentPin, db: Session = Depends(get_db),
    institute: Institute = Depends(get_current_institute_admin),
):
    """Activate (or reset) the parent login for this student, without needing a teacher assigned."""
    student = _institute_student(db, institute, student_id)
    student.parent_pin_hash = hash_password(payload.pin)
    lockout.clear_student(db, student.phone)  # a reset also lifts any wrong-guess lock
    db.commit()
    return {"status": "parent pin updated"}


@router.get("/students/{student_id}/attendance-summary", response_model=AttendanceSummary)
def institute_student_attendance(
    student_id: str, db: Session = Depends(get_db),
    institute: Institute = Depends(get_current_institute_admin),
):
    from .attendance import _summary_for
    student = _institute_student(db, institute, student_id)
    return _summary_for(db, student.id)


@router.get("/students/{student_id}/tests", response_model=List[TestAttemptOut])
def institute_student_tests(
    student_id: str, db: Session = Depends(get_db),
    institute: Institute = Depends(get_current_institute_admin),
):
    student = _institute_student(db, institute, student_id)
    rows = (
        db.query(TestAttempt, Test.title)
        .join(Test, Test.id == TestAttempt.test_id)
        .filter(TestAttempt.student_id == student.id, TestAttempt.submitted_at.isnot(None))
        .order_by(TestAttempt.submitted_at.desc())
        .all()
    )
    return [
        TestAttemptOut(
            id=a.id, test_id=a.test_id, test_title=title, started_at=a.started_at,
            submitted_at=a.submitted_at, score=a.score, max_score=a.max_score, graded_at=a.graded_at,
            is_flagged=bool(a.is_flagged), flag_count=a.flag_count or 0,
        )
        for a, title in rows
    ]


# ======================= classes: timetable, cancel / reschedule, class attendance (gap audit B5) =======================
CLASS_STATUSES = ("scheduled", "completed", "cancelled")
MAX_TIMETABLE_DAYS = 92
MAX_TIMETABLE_ROWS = 300


def _institute_class(db: Session, institute: Institute, class_id: str) -> ClassSession:
    c = db.query(ClassSession).filter(ClassSession.id == class_id, ClassSession.institute_id == institute.id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Class not found")
    return c


def _class_rows(db: Session, institute_id: str, sessions: list[ClassSession]) -> list[InstituteClassRow]:
    """Teacher names, roster sizes and attendance counts for a page of classes: three grouped queries
    (never one per class, never loading attendance rows)."""
    if not sessions:
        return []
    ids = [c.id for c in sessions]
    batch_ids = {c.batch_id for c in sessions}
    teacher_ids = {c.teacher_id for c in sessions if c.teacher_id}
    teachers = dict(db.query(Teacher.id, Teacher.name).filter(Teacher.id.in_(teacher_ids)).all()) if teacher_ids else {}
    roster = dict(
        db.query(Student.batch_id, func.count(Student.id))
        .filter(Student.institute_id == institute_id, Student.batch_id.in_(batch_ids))
        .group_by(Student.batch_id).all()
    )
    one = lambda cond: func.coalesce(func.sum(case((cond, 1), else_=0)), 0)  # noqa: E731
    marks = {
        sid: (int(p), int(l), int(a), int(r))
        for sid, p, l, a, r in (
            db.query(
                AttendanceRecord.class_session_id,
                one(AttendanceRecord.present.is_(True)),
                one(and_(AttendanceRecord.present.is_(True), AttendanceRecord.late.is_(True))),
                one(AttendanceRecord.present.isnot(True)),
                one(Student.batch_id == ClassSession.batch_id),   # marks that belong to today's roster
            )
            .join(ClassSession, ClassSession.id == AttendanceRecord.class_session_id)
            .join(Student, Student.id == AttendanceRecord.student_id)
            .filter(AttendanceRecord.class_session_id.in_(ids))
            .group_by(AttendanceRecord.class_session_id).all()
        )
    }
    out = []
    for c in sessions:
        present, late, absent, in_roster = marks.get(c.id, (0, 0, 0, 0))
        n = roster.get(c.batch_id, 0)
        out.append(InstituteClassRow(
            id=c.id, batch_id=c.batch_id, batch_name=c.batch.name if c.batch else "", subject=c.subject,
            teacher_id=c.teacher_id, teacher_name=teachers.get(c.teacher_id),
            start_time=c.start_time, end_time=c.end_time, status=classes_router.effective_status(c),
            cancel_reason=c.cancel_reason, student_count=n, present_count=present, late_count=late,
            absent_count=absent, unmarked_count=max(0, n - in_roster),
        ))
    return out


@router.get("/classes", response_model=List[InstituteClassRow])
def institute_timetable(
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    batch_id: Optional[str] = None,
    teacher_id: Optional[str] = None,
    status: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    institute: Institute = Depends(get_current_institute_admin),
):
    """Every class of the institute in a date window (local dates, both inclusive; default: the last 7
    days to the next 30), oldest first, with roster size and attendance counts. Capped at 92 days and
    300 classes so the page stays cheap."""
    if status is not None and status not in CLASS_STATUSES:
        raise HTTPException(status_code=422, detail=f"status must be one of: {', '.join(CLASS_STATUSES)}")
    today = to_local(utcnow()).date()
    d_from = date_from or (today - timedelta(days=7))
    d_to = date_to or (d_from + timedelta(days=37) if date_from else today + timedelta(days=30))
    if d_to < d_from:
        raise HTTPException(status_code=400, detail="The end date is before the start date")
    if (d_to - d_from).days > MAX_TIMETABLE_DAYS:
        raise HTTPException(status_code=400, detail=f"Pick a range of at most {MAX_TIMETABLE_DAYS} days")

    now = utcnow()
    q = db.query(ClassSession).filter(
        ClassSession.institute_id == institute.id,
        ClassSession.start_time >= local_day_start_utc(d_from),
        ClassSession.start_time < local_day_start_utc(d_to + timedelta(days=1)),
    )
    if batch_id:
        q = q.filter(ClassSession.batch_id == batch_id)
    if teacher_id:
        q = q.filter(ClassSession.teacher_id == teacher_id)
    if status == "cancelled":
        q = q.filter(ClassSession.status == ClassStatus.cancelled)
    elif status == "completed":
        q = q.filter(ClassSession.status == ClassStatus.scheduled, ClassSession.end_time <= now)
    elif status == "scheduled":
        q = q.filter(ClassSession.status == ClassStatus.scheduled, ClassSession.end_time > now)
    sessions = q.order_by(ClassSession.start_time, ClassSession.id).limit(MAX_TIMETABLE_ROWS).all()
    return _class_rows(db, institute.id, sessions)


@router.post("/classes", response_model=InstituteClassRow)
def admin_schedule_class(
    payload: InstituteClassCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    institute: Institute = Depends(get_current_institute_admin),
):
    """The institute admin schedules a class for one of the institute's batches (audit item 8). Same messages to
    the batch as a teacher-scheduled class (in-app + the existing phone send); the batch's teacher(s) are told
    in-app. A teacher, when given, must belong to this institute AND be assigned to the batch."""
    from ..models import TeacherBatchAssignment
    batch = db.query(Batch).filter(Batch.id == payload.batch_id, Batch.institute_id == institute.id).first()
    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found")
    if payload.teacher_id:
        ok = (db.query(Teacher.id).join(TeacherBatchAssignment, TeacherBatchAssignment.teacher_id == Teacher.id)
              .filter(Teacher.id == payload.teacher_id, Teacher.institute_id == institute.id,
                      TeacherBatchAssignment.batch_id == batch.id).first())
        if not ok:
            raise HTTPException(status_code=400, detail="That teacher is not assigned to this batch. Assign them to the batch first.")
    c = ClassSession(institute_id=institute.id, teacher_id=payload.teacher_id, batch_id=batch.id,
                     subject=payload.subject, start_time=payload.start_time, end_time=payload.end_time,
                     status=ClassStatus.scheduled)
    db.add(c)
    db.commit()
    db.refresh(c)
    from ..timeutil import fmt_local
    when = f"{batch.name} · {fmt_local(c.start_time)}"
    inapp.class_changed(db, c, "class_scheduled", f"New class: {c.subject}", when)
    inapp.class_changed_by_admin(db, c, f"Admin scheduled {c.subject}", when)
    background_tasks.add_task(classes_router._notify_batch, db, institute.id, c.teacher_id, c.batch_id,
                              f"New class scheduled: {c.subject} for {batch.name} on {fmt_local(c.start_time)}", "class_scheduled")
    return _class_rows(db, institute.id, [c])[0]


@router.post("/classes/{class_id}/cancel", response_model=InstituteClassRow)
def admin_cancel_class(
    class_id: str,
    payload: ClassCancel,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    institute: Institute = Depends(get_current_institute_admin),
):
    """Same rules and the same messages to the batch as a teacher's cancel (classes.cancel_session).
    The admin is not told about their own action; the class's teacher(s) are, in-app."""
    c = _institute_class(db, institute, class_id)
    classes_router.cancel_session(db, c, payload.reason, background_tasks,
                                  institute_id=institute.id, teacher_id=c.teacher_id)
    return _class_rows(db, institute.id, [c])[0]


@router.post("/classes/{class_id}/reschedule", response_model=InstituteClassRow)
def admin_reschedule_class(
    class_id: str,
    payload: ClassReschedule,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    institute: Institute = Depends(get_current_institute_admin),
):
    c = _institute_class(db, institute, class_id)
    classes_router.reschedule_session(db, c, payload, background_tasks,
                                      institute_id=institute.id, teacher_id=c.teacher_id, by_admin=True)
    return _class_rows(db, institute.id, [c])[0]


@router.get("/classes/{class_id}/attendance", response_model=InstituteClassAttendance)
def admin_class_attendance(
    class_id: str,
    db: Session = Depends(get_db),
    institute: Institute = Depends(get_current_institute_admin),
):
    """Who was present / late / absent / not marked for one class. The roster is the batch as it is now
    plus anyone who has a mark for this class (so a student moved to another batch afterwards keeps
    their history here)."""
    c = _institute_class(db, institute, class_id)
    marks = {r.student_id: r for r in db.query(AttendanceRecord).filter(AttendanceRecord.class_session_id == c.id)}
    students = db.query(Student).filter(
        Student.institute_id == institute.id,
        or_(Student.batch_id == c.batch_id, Student.id.in_(list(marks))) if marks else Student.batch_id == c.batch_id,
    ).order_by(Student.name, Student.id).all()

    def status_of(sid: str) -> str:
        r = marks.get(sid)
        if r is None:
            return "unmarked"
        return "absent" if not r.present else ("late" if r.late else "present")

    return InstituteClassAttendance(
        session=_class_rows(db, institute.id, [c])[0],
        students=[ClassAttendanceStudent(student_id=s.id, name=s.name, status=status_of(s.id)) for s in students],
    )


# ======================= tests: list + delete (gap audit B5; the teacher's own routes are in routers/tests.py) =======================
@router.get("/tests", response_model=List[InstituteTestRow])
def admin_list_tests(
    db: Session = Depends(get_db),
    institute: Institute = Depends(get_current_institute_admin),
):
    tests = db.query(Test).filter(Test.institute_id == institute.id).order_by(Test.title, Test.id).limit(500).all()
    if not tests:
        return []
    ids = [t.id for t in tests]
    q_counts = dict(db.query(Question.test_id, func.count(Question.id)).filter(Question.test_id.in_(ids)).group_by(Question.test_id).all())
    a_counts = dict(db.query(TestAttempt.test_id, func.count(TestAttempt.id)).filter(TestAttempt.test_id.in_(ids)).group_by(TestAttempt.test_id).all())
    tids = {t.teacher_id for t in tests if t.teacher_id}
    teachers = dict(db.query(Teacher.id, Teacher.name).filter(Teacher.id.in_(tids)).all()) if tids else {}
    return [
        InstituteTestRow(
            id=t.id, title=t.title, test_type=t.test_type.value, duration_minutes=t.duration_minutes,
            batch_id=t.batch_id, batch_name=t.batch.name if t.batch else None,
            teacher_name=teachers.get(t.teacher_id), question_count=q_counts.get(t.id, 0), attempt_count=a_counts.get(t.id, 0),
        )
        for t in tests
    ]


@router.delete("/tests/{test_id}")
def admin_delete_test(
    test_id: str,
    force: bool = False,
    db: Session = Depends(get_db),
    institute: Institute = Depends(get_current_institute_admin),
):
    """Same rule as the teacher's delete: a test with student attempts needs `?force=true` (409 with the
    count otherwise). Another institute's test is a 404."""
    test = db.query(Test).filter(Test.id == test_id, Test.institute_id == institute.id).first()
    if not test:
        raise HTTPException(status_code=404, detail="Test not found")
    removed = delete_test(db, test, force=force)
    db.commit()
    return {"status": "deleted", "attempts_deleted": removed}
