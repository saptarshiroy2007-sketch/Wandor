from typing import List
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Response
from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Announcement, ParentRequest, Student, FeeRecord, TestAttempt, Test
from ..scoping import student_test_scope
from ..ratelimit import rate_limit
from ..schemas import (
    ClassOut,
    StudentOut, AttendanceSummary, FeeRecordOut, TestAttemptOut,
    MyFeesOut, CreateOrderRequest, VerifyFeePayment, ReceiptOut,
    AnnouncementOut, ParentRequestCreate, ParentRequestOut, AttendanceMonth,
)
from ..services.report import build_report_pdf
from ..services import events
from .communications import announcement_out, announcements_for_student
from .classes import student_classes
from ..auth import get_current_parent
from . import payments
from .attendance import _summary_for, _monthly_for

router = APIRouter(prefix="/parents", tags=["parents"])

# The parent view is a dashboard, not a management surface: everything is read-only
# EXCEPT paying the child's fees (the three fee-payment routes further down) and sending the
# teacher a message / PTM request (POST /requests). Scoping is baked into the token itself via get_current_parent -
# it can only ever resolve to the one linked child - so there's no separate ownership
# check per endpoint the way there is for teacher routes checking institute_id.


@router.get("/me", response_model=StudentOut)
def my_child(
    db: Session = Depends(get_db),
    child: Student = Depends(get_current_parent),
):
    """Basic profile of the child this parent token is linked to."""
    return StudentOut(
        id=child.id, name=child.name, phone=child.phone, parent_phone=child.parent_phone,
        batch_id=child.batch_id, batch_name=child.batch.name if child.batch else None,
        has_login=child.hashed_password is not None,
        has_parent_login=child.parent_pin_hash is not None,
    )


@router.get("/attendance", response_model=AttendanceSummary)
def my_child_attendance(
    db: Session = Depends(get_db),
    child: Student = Depends(get_current_parent),
):
    return _summary_for(db, child.id)


@router.get("/attendance/monthly", response_model=List[AttendanceMonth])
def my_child_attendance_monthly(
    months: int = Query(default=6, ge=1, le=12),
    db: Session = Depends(get_db),
    child: Student = Depends(get_current_parent),
):
    """On-time / late / absent counts per calendar month, oldest first, for the dashboard bar chart."""
    return _monthly_for(db, child.id, months)


@router.get("/fees", response_model=List[FeeRecordOut])
def my_child_fees(
    db: Session = Depends(get_db),
    child: Student = Depends(get_current_parent),
):
    """(Older, thinner view - the dashboard now uses /my-fees.) All fee records for this child, paid and unpaid - lets a parent see payment
    history, not just what's currently due (that narrower view is payments.py's
    teacher-facing /payments/due, which is intentionally different in scope)."""
    return db.query(FeeRecord).filter(FeeRecord.student_id == child.id).all()


# ---------- Paying the child's fees ----------
# Same flow as the student's own /payments/* routes - see the shared helpers in
# routers/payments.py. Reachable only with a PARENT token (a student/teacher token is
# rejected by get_current_parent), and only ever touches the one linked child's fees.
# Own rate-limit bucket so a parent and child on the same account don't share a quota.
@router.get("/my-fees", response_model=MyFeesOut)
def my_child_fees_payable(
    db: Session = Depends(get_db),
    child: Student = Depends(get_current_parent),
):
    """Like /fees but with description/paid-on and whether online payment is available."""
    return payments.my_fees_for(db, child)


@router.post("/create-order",
             dependencies=[Depends(rate_limit("parent-create-order", "rate_limit_payment_per_min"))])
def parent_create_order(
    payload: CreateOrderRequest,
    db: Session = Depends(get_db),
    child: Student = Depends(get_current_parent),
):
    return payments.create_order_for(db, child, payload, "parent")


@router.post("/verify", dependencies=[Depends(rate_limit("parent-verify", "rate_limit_verify_per_min"))])
def parent_verify_payment(
    payload: VerifyFeePayment,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    child: Student = Depends(get_current_parent),
):
    return payments.verify_payment_for(db, child, payload, background_tasks, "parent")


@router.get("/receipts/{payment_id}", response_model=ReceiptOut)
def parent_receipt(
    payment_id: str,
    db: Session = Depends(get_db),
    child: Student = Depends(get_current_parent),
):
    return payments.receipt_for_student(db, child, payment_id)


@router.get("/tests", response_model=List[TestAttemptOut])
def my_child_test_results(
    db: Session = Depends(get_db),
    child: Student = Depends(get_current_parent),
):
    """Submitted test attempts only - an in-progress attempt (submitted_at is null)
    isn't shown here since there's no score yet and showing a half-done attempt
    would just be confusing on a parent dashboard."""
    attempts = (
        db.query(TestAttempt, Test.title)
        .join(Test, Test.id == TestAttempt.test_id)
        .filter(TestAttempt.student_id == child.id, TestAttempt.submitted_at.isnot(None))
        .order_by(TestAttempt.submitted_at.desc())
        .all()
    )
    return [
        TestAttemptOut(
            id=a.id, test_id=a.test_id, test_title=title,
            started_at=a.started_at, submitted_at=a.submitted_at,
            score=a.score, max_score=a.max_score, graded_at=a.graded_at,
            is_flagged=a.is_flagged, flag_count=a.flag_count,
        )
        for a, title in attempts
    ]


# ---------- Announcements, messages / PTM requests, report ----------
@router.get("/announcements", response_model=List[AnnouncementOut])
def my_child_announcements(
    db: Session = Depends(get_db),
    child: Student = Depends(get_current_parent),
):
    """Notices from the child's teacher/institute: ones for everyone, plus ones for the child's batch."""
    return announcements_for_student(db, child)


@router.get("/classes", response_model=List[ClassOut])
def my_child_classes(
    db: Session = Depends(get_db),
    child: Student = Depends(get_current_parent),
):
    """The child's class schedule, cancelled classes included, so a parent can SEE a cancellation
    in the app even when the WhatsApp/SMS never arrived (or no parent phone is saved)."""
    return student_classes(db, child)


@router.get("/requests", response_model=List[ParentRequestOut])
def my_requests(
    db: Session = Depends(get_db),
    child: Student = Depends(get_current_parent),
):
    """This parent's own messages / PTM requests with their status and any reply."""
    return (
        db.query(ParentRequest).filter(ParentRequest.student_id == child.id)
        .order_by(ParentRequest.created_at.desc()).limit(30).all()
    )


MAX_OPEN_REQUESTS = 10


@router.post("/requests", response_model=ParentRequestOut,
             dependencies=[Depends(rate_limit("parent-request", "rate_limit_parent_request_per_min"))])
def send_request(
    payload: ParentRequestCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    child: Student = Depends(get_current_parent),
):
    """Message the teacher or ask for a parent-teacher meeting. Lands in the teacher's inbox."""
    open_count = db.query(ParentRequest).filter(
        ParentRequest.student_id == child.id, ParentRequest.status != "resolved").count()
    if open_count >= MAX_OPEN_REQUESTS:
        raise HTTPException(status_code=400, detail="You have several requests the teacher hasn't closed yet. Please wait for a reply.")
    if payload.kind == "ptm" and not payload.preferred_time:
        raise HTTPException(status_code=422, detail="Tell the teacher when suits you for the meeting.")
    r = ParentRequest(
        institute_id=child.institute_id, teacher_id=child.teacher_id, student_id=child.id,
        kind=payload.kind,
        subject=payload.subject or ("Parent-teacher meeting request" if payload.kind == "ptm" else None),
        body=payload.body, preferred_time=payload.preferred_time if payload.kind == "ptm" else None,
    )
    db.add(r)
    db.commit()
    db.refresh(r)
    background_tasks.add_task(events.parent_request_sent, r.id)
    return r


@router.get("/report")
def my_child_report(
    db: Session = Depends(get_db),
    child: Student = Depends(get_current_parent),
):
    """Progress report PDF: attendance, submitted tests, fees."""
    attempts = (
        db.query(TestAttempt, Test.title).join(Test, Test.id == TestAttempt.test_id)
        .filter(TestAttempt.student_id == child.id, TestAttempt.submitted_at.isnot(None))
        .order_by(TestAttempt.submitted_at.desc()).all()
    )
    fees = db.query(FeeRecord).filter(FeeRecord.student_id == child.id).order_by(FeeRecord.due_date).all()
    pdf = build_report_pdf(
        child_name=child.name, batch_name=child.batch.name if child.batch else None,
        attendance=_summary_for(db, child.id), monthly=_monthly_for(db, child.id, 6),
        tests=[(title, a.submitted_at, a.score, a.max_score) for a, title in attempts],
        fees=fees,
    )
    safe = "".join(c if c.isalnum() else "-" for c in child.name).strip("-") or "student"
    return Response(content=pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="progress-report-{safe}.pdf"'})
