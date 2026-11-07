"""In-app notifications (what the bell in the webapp shows; migration 0023).

Same events as the WhatsApp/SMS layer (services/events.py + the routers), but written to the
`notifications` table by RECIPIENT ID, so it works whether or not a phone number is set and whether
or not WhatsApp/SMS delivery worked. Every public function here commits itself and NEVER raises:
the action that triggered it (cancelling a class, ...) has already been saved, and a notification
failure must not undo or break it. Call these BEFORE the external sends, so a provider crash can't
stop the in-app row.

Recipients: 'teacher' / 'institute_admin' = that account's id. 'student' and 'parent' = the STUDENT's
id (a parent token is scoped to one child). A parent only gets a row if the child has a parent
login (parent_pin_hash): otherwise nobody can read it.
"""
import functools
import logging

from sqlalchemy import and_

from ..models import Notification, Student, Teacher, TeacherBatchAssignment

log = logging.getLogger(__name__)

TEACHER, STUDENT, PARENT, ADMIN = "teacher", "student", "parent", "institute_admin"

# Where clicking a notification goes, by (kind, recipient role). Chosen here, never from user input.
_LINKS = {
    ("class_scheduled", STUDENT): "/home#classes", ("class_scheduled", PARENT): "/parent#classes",
    ("class_rescheduled", STUDENT): "/home#classes", ("class_rescheduled", PARENT): "/parent#classes",
    ("class_cancelled", STUDENT): "/home#classes", ("class_cancelled", PARENT): "/parent#classes",
    ("class_cancelled_staff", ADMIN): "/institute/oversight#activity",
    ("class_changed_by_admin", TEACHER): "/",
    ("attendance_absent", PARENT): "/parent#attendance",
    ("test_result", STUDENT): "/home#results", ("test_result", PARENT): "/parent#tests",
    ("announcement", STUDENT): "/home#announcements", ("announcement", PARENT): "/parent#announcements",
    ("parent_request", TEACHER): "/", ("parent_request", ADMIN): "/institute/oversight#inbox",
    ("parent_reply", PARENT): "/parent#contact",
    ("admin_reply_staff", TEACHER): "/",
    ("teacher_message", PARENT): "/parent#contact",
    ("student_inquiry", TEACHER): "/",
    ("teacher_message_student", STUDENT): "/home#contact",
}


def clip(text: str | None, n: int = 300) -> str | None:
    if text is None:
        return None
    t = " ".join(text.split())
    return t if len(t) <= n else t[: n - 1] + "…"


def _safe(fn):
    @functools.wraps(fn)
    def wrapper(db, *args, **kwargs):
        try:
            fn(db, *args, **kwargs)
            db.commit()
        except Exception:  # noqa: BLE001
            log.exception("in-app notification %s failed", fn.__name__)
            db.rollback()
    return wrapper


def _add(db, role: str, recipient_id: str | None, kind: str, title: str, body: str | None) -> None:
    if not recipient_id:
        return
    db.add(Notification(recipient_role=role, recipient_id=recipient_id, kind=kind,
                        title=clip(title, 140) or "", body=clip(body), link=_LINKS.get((kind, role))))


def _add_family(db, students, kind: str, title: str, body: str | None) -> None:
    """One row for each student, plus one for the parent where the parent has a login."""
    for s in students:
        _add(db, STUDENT, s.id, kind, title, body)
        if s.parent_pin_hash:
            _add(db, PARENT, s.id, kind, title, body)


# ---------------------------- generic: used by services/events.py ----------------------------
@_safe
def notify_people(db, recipients, kind: str, title: str, body: str | None = None) -> None:
    """recipients: iterable of (role, id). Duplicates are dropped."""
    for role, rid in dict.fromkeys(recipients):
        _add(db, role, rid, kind, title, body)


# ---------------------------- classes ----------------------------
def _batch_students(db, institute_id, teacher_id, batch_id):
    """Same scoping rule as classes._notify_batch (an independent teacher's students are matched by
    teacher_id so two freelancers sharing nothing never notify each other's students)."""
    if not batch_id:
        return []
    scope = (Student.institute_id == institute_id if institute_id is not None
             else and_(Student.institute_id.is_(None), Student.teacher_id == teacher_id))
    return db.query(Student).filter(scope, Student.batch_id == batch_id).all()


@_safe
def class_changed(db, session, kind: str, title: str, body: str | None) -> None:
    """kind: class_scheduled | class_rescheduled | class_cancelled -> the batch's students and parents."""
    _add_family(db, _batch_students(db, session.institute_id, session.teacher_id, session.batch_id), kind, title, body)


@_safe
def class_cancelled_staff(db, session, teacher, title: str, body: str | None) -> None:
    """The institute admin hears that one of their teachers cancelled. No-op for a freelancer."""
    if teacher.institute_id:
        _add(db, ADMIN, teacher.institute_id, "class_cancelled_staff", title, body)


@_safe
def class_changed_by_admin(db, session, title: str, body: str | None) -> None:
    """The institute admin cancelled / rescheduled a class: tell the teacher who owns it and the
    teachers assigned to its batch (never the admin: it is their own action)."""
    ids = {session.teacher_id} if session.teacher_id else set()
    if session.institute_id and session.batch_id:
        ids |= {i for (i,) in db.query(Teacher.id)
                .join(TeacherBatchAssignment, TeacherBatchAssignment.teacher_id == Teacher.id)
                .filter(Teacher.institute_id == session.institute_id,
                        TeacherBatchAssignment.batch_id == session.batch_id)}
    for tid in ids:
        _add(db, TEACHER, tid, "class_changed_by_admin", title, body)


# ---------------------------- attendance / tests ----------------------------
@_safe
def absent(db, session, students) -> None:
    for s in students:
        if s.parent_pin_hash:
            batch = f" ({session.batch.name})" if session.batch else ""
            _add(db, PARENT, s.id, "attendance_absent", f"{s.name} was marked absent",
                 f"{session.subject}{batch}")


@_safe
def test_result(db, student, title: str, body: str | None) -> None:
    _add_family(db, [student], "test_result", title, body)


# ---------------------------- announcements ----------------------------
@_safe
def announcement(db, a) -> None:
    """A notice (teacher's or the institute admin's) -> the students and parents who can see it:
    everyone at that institute / that freelancer, or just the batch if it has one."""
    q = db.query(Student)
    if a.institute_id is not None:
        q = q.filter(Student.institute_id == a.institute_id)
    elif a.teacher_id is not None:
        q = q.filter(Student.institute_id.is_(None), Student.teacher_id == a.teacher_id)
    else:
        return
    if a.batch_id:
        q = q.filter(Student.batch_id == a.batch_id)
    _add_family(db, q.all(), "announcement", f"New notice: {a.title}", a.body)


# ---------------------------- B6 direct messages ----------------------------
@_safe
def teacher_message(db, student, teacher_name: str, body: str) -> None:
    """A teacher wrote to this child's parent. Only a parent WITH a login gets a row (see module docstring)."""
    if student.parent_pin_hash:
        _add(db, PARENT, student.id, "teacher_message", f"{teacher_name} sent you a message about {student.name}", body)


@_safe
def student_inquiry(db, student, teacher_ids, body: str) -> None:
    """A student asked their teachers to contact them. In-app only, never a phone message."""
    for tid in dict.fromkeys(teacher_ids):
        _add(db, TEACHER, tid, "student_inquiry", f"{student.name} would like you to contact them", body)


@_safe
def teacher_message_student(db, student, teacher_name: str, body: str) -> None:
    """A teacher wrote to this student. In-app only, never a phone message (same cost rule as inquiries)."""
    _add(db, STUDENT, student.id, "teacher_message_student", f"{teacher_name} sent you a message", body)


# ---------------------------- clean-up ----------------------------
def purge(db, roles: tuple[str, ...], recipient_id: str) -> None:
    """Delete everything addressed to a person who is being deleted. Caller commits."""
    db.query(Notification).filter(Notification.recipient_role.in_(roles),
                                  Notification.recipient_id == recipient_id).delete(synchronize_session=False)
