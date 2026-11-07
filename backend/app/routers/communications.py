"""Teacher side of parent communication (migration 0020): post announcements, and see / answer
the messages and PTM requests parents send from their dashboard.

Scoping (roles plan): an institute teacher sees only announcements and parent requests for
their ASSIGNED batches (inbox is per-teacher); an independent teacher sees their own students' parents."""
from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..auth import get_current_teacher
from ..database import get_db
from ..models import Announcement, Batch, ParentRequest, Student, Teacher
from ..schemas import (
    AnnouncementCreate, AnnouncementOut, ParentRequestUpdate, TeacherParentRequestOut,
)
from ..services import events, inapp
from ..scoping import teacher_scope, parent_request_scope, forbid_institute_teacher, owner_scope, is_institute_teacher

router = APIRouter(tags=["communications"])


def announcement_out(a: Announcement, db: Session) -> AnnouncementOut:
    author = db.get(Teacher, a.teacher_id) if a.teacher_id else None
    return AnnouncementOut(
        id=a.id, title=a.title, body=a.body, batch_id=a.batch_id,
        batch_name=a.batch.name if a.batch else None,
        author_name=author.name if author else None,
        from_admin=a.teacher_id is None and a.institute_id is not None, priority=a.priority or "normal",
        created_at=a.created_at,
    )


def announcements_for_student(db: Session, student) -> list[AnnouncementOut]:
    """Notices a student (or their parent) may see: ones for everyone at their teacher/institute,
    plus ones for the student's own batch. One query shared by /parents/announcements and
    /students/me/announcements so the two audiences can never drift apart."""
    from sqlalchemy import or_
    from ..scoping import student_test_scope
    q = db.query(Announcement).filter(student_test_scope(Announcement, student))
    q = q.filter(or_(Announcement.batch_id.is_(None), Announcement.batch_id == student.batch_id))
    return [announcement_out(a, db) for a in q.order_by(Announcement.created_at.desc()).limit(20).all()]


@router.post("/announcements", response_model=AnnouncementOut)
def create_announcement(
    payload: AnnouncementCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    teacher: Teacher = Depends(get_current_teacher),
):
    if not payload.batch_id and teacher.institute_id is not None:
        # roles plan: institute-wide announcements are the institute admin's; a teacher posts to a batch
        raise HTTPException(status_code=403, detail="Pick one of your assigned batches")
    if payload.batch_id:
        # Same rule as students: the batch has to be in this teacher's own scope.
        if not db.query(Batch).filter(Batch.id == payload.batch_id, teacher_scope(db, Batch, teacher)).first():
            raise HTTPException(status_code=404, detail="Batch not found")
    a = Announcement(
        institute_id=teacher.institute_id, teacher_id=teacher.id, batch_id=payload.batch_id or None,
        title=payload.title, body=payload.body, priority=payload.priority,
    )
    db.add(a)
    db.commit()
    db.refresh(a)
    inapp.announcement(db, a)  # students + parents who can see it
    if a.priority == "important":
        background_tasks.add_task(events.important_notice_posted, a.id)  # phones too, if the switch is on
    return announcement_out(a, db)


@router.get("/announcements", response_model=List[AnnouncementOut])
def list_announcements(db: Session = Depends(get_db), teacher: Teacher = Depends(get_current_teacher)):
    """A freelancer sees their own notices. An institute teacher sees what their students see: the
    institute-wide notices (no batch) and the notices for their ASSIGNED batches, whoever wrote them
    (the admin's included). teacher_scope alone would hide the institute-wide ones."""
    from sqlalchemy import or_
    from ..scoping import assigned_batch_ids
    if is_institute_teacher(teacher):
        scope = (Announcement.institute_id == teacher.institute_id) & or_(
            Announcement.batch_id.is_(None), Announcement.batch_id.in_(assigned_batch_ids(db, teacher)))
    else:
        scope = teacher_scope(db, Announcement, teacher)
    rows = db.query(Announcement).filter(scope).order_by(Announcement.created_at.desc()).limit(50).all()
    return [announcement_out(a, db) for a in rows]


@router.delete("/announcements/{announcement_id}")
def delete_announcement(
    announcement_id: str,
    db: Session = Depends(get_db),
    teacher: Teacher = Depends(get_current_teacher),
):
    # Only the author may delete: an institute teacher can SEE the admin's notices but not remove them.
    a = db.query(Announcement).filter(Announcement.id == announcement_id, teacher_scope(db, Announcement, teacher),
                                      Announcement.teacher_id == teacher.id).first()
    if not a:
        raise HTTPException(status_code=404, detail="Announcement not found")
    db.delete(a)
    db.commit()
    return {"status": "deleted"}


def request_out(r: ParentRequest) -> TeacherParentRequestOut:
    s = r.student
    return TeacherParentRequestOut(
        id=r.id, kind=r.kind, subject=r.subject, body=r.body, preferred_time=r.preferred_time,
        status=r.status, reply=r.reply, replied_at=r.replied_at, created_at=r.created_at,
        student_id=r.student_id, student_name=s.name if s else "Student",
        batch_name=s.batch.name if s and s.batch else None,
    )


@router.get("/parent-requests", response_model=List[TeacherParentRequestOut])
def list_parent_requests(
    status: Optional[str] = Query(default=None, pattern="^(new|seen|resolved|open)$"),
    db: Session = Depends(get_db),
    teacher: Teacher = Depends(get_current_teacher),
):
    """Newest first. status=open means new + seen (not yet resolved)."""
    q = db.query(ParentRequest).filter(parent_request_scope(db, teacher))
    if status == "open":
        q = q.filter(ParentRequest.status != "resolved")
    elif status:
        q = q.filter(ParentRequest.status == status)
    return [request_out(r) for r in q.order_by(ParentRequest.created_at.desc()).limit(100).all()]


@router.patch("/parent-requests/{request_id}", response_model=TeacherParentRequestOut)
def update_parent_request(
    request_id: str,
    payload: ParentRequestUpdate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    teacher: Teacher = Depends(get_current_teacher),
):
    r = db.query(ParentRequest).filter(ParentRequest.id == request_id, parent_request_scope(db, teacher)).first()
    if not r:
        raise HTTPException(status_code=404, detail="Request not found")
    reply = (payload.reply or "").strip()
    if reply:
        r.reply = reply
        r.replied_at = datetime.utcnow()
        r.replied_by_teacher_id = teacher.id
        r.status = payload.status or "resolved"  # answering a request closes it unless told otherwise
        background_tasks.add_task(events.reply_sent, r.id, False)
    elif payload.status:
        r.status = payload.status
    else:
        raise HTTPException(status_code=400, detail="Nothing to update")
    db.commit()
    db.refresh(r)
    return request_out(r)
