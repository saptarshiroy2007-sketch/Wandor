"""B6 messaging (migration 0024). Rules agreed with the owner, 2026-11-05:
 - a teacher can message ONE parent, only for a student in their own scope. In-app first; a phone message only
   when the parent has no login AND the account's phone switch is on (platform admin flips it, default off).
 - a student can send their batch teachers a "please contact me" inquiry: in-app only, never a phone message.
 - the phone switch is read here (GET /phone-alerts); writing it is /admin/... only."""
from datetime import timedelta
from typing import List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..auth import get_current_parent, get_current_student, get_current_teacher
from ..database import get_db
from ..models import Batch, DirectMessage, Student, Teacher
from ..ratelimit import rate_limit
from ..schemas import (
    DirectMessageOut, ParentMessageCreate, PhoneAlertsState, StudentInquiryCreate, StudentMessageCreate,
)
from ..scoping import teacher_scope
from ..services import events, inapp
from ..timeutil import utcnow

router = APIRouter(tags=["messages"])

TO_PARENT, FROM_STUDENT, TO_STUDENT = "to_parent", "from_student", "to_student"
MAX_INQUIRIES_PER_DAY = 20


def _out(m: DirectMessage, db: Session, names: dict) -> DirectMessageOut:
    s = m.student
    sender = names.get(m.sender_teacher_id) if m.sender_teacher_id else None
    return DirectMessageOut(
        id=m.id, student_id=m.student_id, body=m.body, created_at=m.created_at,
        from_name=(sender or "Your teacher") if m.direction in (TO_PARENT, TO_STUDENT) else None,
        student_name=s.name if s else None, batch_name=s.batch.name if s and s.batch else None,
    )


def _sender_names(db: Session, rows) -> dict:
    ids = {m.sender_teacher_id for m in rows if m.sender_teacher_id}
    return dict(db.query(Teacher.id, Teacher.name).filter(Teacher.id.in_(ids)).all()) if ids else {}


def _my_students(db: Session, teacher: Teacher):
    """Sub-query of the student ids this teacher may message / hear from (freelancer: own, institute teacher:
    their assigned batches)."""
    return db.query(Student.id).filter(teacher_scope(db, Student, teacher))


# ---------------- the money switch (read side) ----------------
@router.get("/phone-alerts", response_model=PhoneAlertsState)
def my_phone_alerts(db: Session = Depends(get_db), teacher: Teacher = Depends(get_current_teacher)):
    """Whether important notices / parent messages may go to phones for this teacher's account: the institute's
    switch for an institute teacher, their own for a freelancer."""
    return PhoneAlertsState(enabled=events.phone_alerts_on(db, teacher.institute_id, teacher.id))


# ---------------- teacher -> one parent ----------------
@router.post("/parent-messages", response_model=DirectMessageOut,
             dependencies=[Depends(rate_limit("teacher-message", "rate_limit_teacher_message_per_min"))])
def message_a_parent(
    payload: ParentMessageCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    teacher: Teacher = Depends(get_current_teacher),
):
    student = db.query(Student).filter(Student.id == payload.student_id, teacher_scope(db, Student, teacher)).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")
    m = DirectMessage(institute_id=student.institute_id, teacher_id=student.teacher_id, student_id=student.id,
                      direction=TO_PARENT, sender_teacher_id=teacher.id, body=payload.body)
    db.add(m)
    db.commit()
    db.refresh(m)
    inapp.teacher_message(db, student, teacher.name, payload.body)  # in-app BEFORE any phone send
    background_tasks.add_task(events.teacher_message_sent, m.id)
    return _out(m, db, {teacher.id: teacher.name})


@router.get("/parent-messages", response_model=List[DirectMessageOut])
def my_sent_parent_messages(
    student_id: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    teacher: Teacher = Depends(get_current_teacher),
):
    """What teachers wrote to parents of the students in this teacher's scope, newest first."""
    q = db.query(DirectMessage).filter(DirectMessage.direction == TO_PARENT,
                                       DirectMessage.student_id.in_(_my_students(db, teacher)))
    if student_id:
        q = q.filter(DirectMessage.student_id == student_id)
    rows = q.order_by(DirectMessage.created_at.desc()).limit(100).all()
    names = _sender_names(db, rows)
    return [_out(m, db, names) for m in rows]


@router.get("/parents/messages", response_model=List[DirectMessageOut])
def messages_for_my_child(db: Session = Depends(get_db), child: Student = Depends(get_current_parent)):
    """Messages teachers wrote to this child's parent."""
    rows = (db.query(DirectMessage).filter(DirectMessage.student_id == child.id, DirectMessage.direction == TO_PARENT)
            .order_by(DirectMessage.created_at.desc()).limit(50).all())
    names = _sender_names(db, rows)
    return [_out(m, db, names) for m in rows]


# ---------------- student -> teachers ----------------
def _inquiry_recipients(db: Session, student: Student) -> list:
    if student.institute_id is None:
        return [student.teacher_id] if student.teacher_id else []
    return events._batch_teacher_ids(db, student.institute_id, student.batch_id)


@router.post("/students/me/inquiries", response_model=DirectMessageOut,
             dependencies=[Depends(rate_limit("student-inquiry", "rate_limit_student_inquiry_per_min"))])
def send_inquiry(
    payload: StudentInquiryCreate,
    db: Session = Depends(get_db),
    student: Student = Depends(get_current_student),
):
    recipients = _inquiry_recipients(db, student)
    if not recipients:
        raise HTTPException(status_code=400, detail="No teacher is assigned to your batch yet, so there is nobody to message.")
    since = utcnow() - timedelta(days=1)
    if db.query(DirectMessage).filter(DirectMessage.student_id == student.id, DirectMessage.direction == FROM_STUDENT,
                                      DirectMessage.created_at >= since).count() >= MAX_INQUIRIES_PER_DAY:
        raise HTTPException(status_code=429, detail="You have sent a lot of messages today. Please wait for your teacher to reply.")
    m = DirectMessage(institute_id=student.institute_id, teacher_id=student.teacher_id, student_id=student.id,
                      direction=FROM_STUDENT, body=payload.body)
    db.add(m)
    db.commit()
    db.refresh(m)
    inapp.student_inquiry(db, student, recipients, payload.body)  # in-app only: never a phone message
    return _out(m, db, {})


@router.get("/students/me/inquiries", response_model=List[DirectMessageOut])
def my_inquiries(db: Session = Depends(get_db), student: Student = Depends(get_current_student)):
    rows = (db.query(DirectMessage).filter(DirectMessage.student_id == student.id, DirectMessage.direction == FROM_STUDENT)
            .order_by(DirectMessage.created_at.desc()).limit(30).all())
    return [_out(m, db, {}) for m in rows]


@router.get("/student-inquiries", response_model=List[DirectMessageOut])
def student_inquiries(db: Session = Depends(get_db), teacher: Teacher = Depends(get_current_teacher)):
    """Inquiries from the students of this teacher's batches (freelancer: their own students)."""
    rows = (db.query(DirectMessage).filter(DirectMessage.direction == FROM_STUDENT,
                                           DirectMessage.student_id.in_(_my_students(db, teacher)))
            .order_by(DirectMessage.created_at.desc()).limit(100).all())
    return [_out(m, db, {}) for m in rows]


# ---------------- teacher -> one student (audit item 7) ----------------
@router.post("/student-messages", response_model=DirectMessageOut,
             dependencies=[Depends(rate_limit("teacher-message", "rate_limit_teacher_message_per_min"))])
def message_a_student(
    payload: StudentMessageCreate,
    db: Session = Depends(get_db),
    teacher: Teacher = Depends(get_current_teacher),
):
    """A teacher writes to ONE student (also how they answer an inquiry). Only for a student in their scope.
    In-app only: never a phone message, so it costs nothing and needs no phone switch."""
    student = db.query(Student).filter(Student.id == payload.student_id, teacher_scope(db, Student, teacher)).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")
    m = DirectMessage(institute_id=student.institute_id, teacher_id=student.teacher_id, student_id=student.id,
                      direction=TO_STUDENT, sender_teacher_id=teacher.id, body=payload.body)
    db.add(m)
    db.commit()
    db.refresh(m)
    inapp.teacher_message_student(db, student, teacher.name, payload.body)
    return _out(m, db, {teacher.id: teacher.name})


@router.get("/student-messages", response_model=List[DirectMessageOut])
def my_sent_student_messages(
    student_id: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    teacher: Teacher = Depends(get_current_teacher),
):
    """What teachers wrote to students in this teacher's scope, newest first."""
    q = db.query(DirectMessage).filter(DirectMessage.direction == TO_STUDENT,
                                       DirectMessage.student_id.in_(_my_students(db, teacher)))
    if student_id:
        q = q.filter(DirectMessage.student_id == student_id)
    rows = q.order_by(DirectMessage.created_at.desc()).limit(100).all()
    names = _sender_names(db, rows)
    return [_out(m, db, names) for m in rows]


@router.get("/students/me/messages", response_model=List[DirectMessageOut])
def messages_for_me(db: Session = Depends(get_db), student: Student = Depends(get_current_student)):
    """Messages teachers wrote to this student."""
    rows = (db.query(DirectMessage).filter(DirectMessage.student_id == student.id, DirectMessage.direction == TO_STUDENT)
            .order_by(DirectMessage.created_at.desc()).limit(50).all())
    names = _sender_names(db, rows)
    return [_out(m, db, names) for m in rows]
