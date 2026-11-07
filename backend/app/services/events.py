"""Who gets told what (owner's notification rules, 2026-11-03). Delivery is WhatsApp-then-SMS through
services.notify.notify, to PHONE NUMBERS: there is no in-app notification centre.

 - teacher cancels a class      -> (students + parents: classes._notify_batch) + the institute admin, if any
 - parent sends a message/PTM   -> the teacher(s) of the student's batch + the institute admin (freelancer: that teacher)
 - teacher or admin replies     -> the parent
 - admin replies / posts        -> the teachers concerned

Every function takes plain ids and opens its OWN session (they run as background tasks after the request's
session is gone). A failed send never raises: the action that triggered it has already been saved.
"""
import logging

from ..database import SessionLocal
from ..models import (
    Announcement, Batch, Institute, NotificationLog, ParentRequest, Student, Teacher, TeacherBatchAssignment,
    ClassSession,
)
from ..timeutil import fmt_local
from .notify import notify
from . import inapp

log = logging.getLogger(__name__)


def _clip(text: str | None, n: int = 160) -> str:
    t = " ".join((text or "").split())
    return t if len(t) <= n else t[: n - 1] + "…"


def deliver(db, institute_id, phones, message: str, template: str | None = None) -> None:
    """Send one message to each distinct non-empty phone and log it. Never raises."""
    for phone in dict.fromkeys(p for p in phones if p):
        try:
            channel = notify(phone, message, template)
        except Exception:  # noqa: BLE001 - a broken provider must not break the caller
            log.exception("notification to %s failed", phone)
            channel = "failed"
        db.add(NotificationLog(institute_id=institute_id, recipient_phone=phone,
                               channel=channel, message=message, status=channel))
    db.commit()


def phone_alerts_on(db, institute_id, teacher_id=None) -> bool:
    """The money switch (migration 0024). An institute's students/teachers follow Institute.phone_alerts_enabled;
    an independent teacher follows their own flag. Default OFF; only the platform admin turns it on."""
    if institute_id:
        inst = db.get(Institute, institute_id)
        return bool(inst and inst.phone_alerts_enabled)
    t = db.get(Teacher, teacher_id) if teacher_id else None
    return bool(t and t.phone_alerts_enabled)


def _batch_teacher_phones(db, institute_id, batch_id) -> list[str]:
    if not institute_id or not batch_id:
        return []
    return [p for (p,) in db.query(Teacher.phone).join(TeacherBatchAssignment, TeacherBatchAssignment.teacher_id == Teacher.id)
            .filter(Teacher.institute_id == institute_id, TeacherBatchAssignment.batch_id == batch_id)]


def _batch_teacher_ids(db, institute_id, batch_id) -> list[str]:
    if not institute_id or not batch_id:
        return []
    return [i for (i,) in db.query(Teacher.id).join(TeacherBatchAssignment, TeacherBatchAssignment.teacher_id == Teacher.id)
            .filter(Teacher.institute_id == institute_id, TeacherBatchAssignment.batch_id == batch_id)]


def _institute_phone(db, institute_id) -> str | None:
    inst = db.get(Institute, institute_id) if institute_id else None
    return inst.owner_phone if inst else None


def _run(fn):
    def wrapper(*args, **kwargs):
        db = SessionLocal()
        try:
            fn(db, *args, **kwargs)
        except Exception:  # noqa: BLE001
            log.exception("%s failed", fn.__name__)
            db.rollback()
        finally:
            db.close()
    wrapper.__name__ = fn.__name__
    return wrapper


@_run
def class_cancelled_staff(db, session_id: str, teacher_id: str):
    """Tell the institute admin that one of their teachers cancelled a class. No-op for a freelancer."""
    s, t = db.get(ClassSession, session_id), db.get(Teacher, teacher_id)
    if not s or not t or not t.institute_id:
        return
    reason = f" Reason: {_clip(s.cancel_reason, 100)}." if s.cancel_reason else ""
    batch = s.batch.name if s.batch else ""
    msg = f"{t.name} cancelled {s.subject} for {batch} ({fmt_local(s.start_time)}).{reason}"
    deliver(db, t.institute_id, [_institute_phone(db, t.institute_id)], msg, "class_cancelled_staff")


@_run
def parent_request_sent(db, request_id: str):
    """A parent wrote to the school: tell the batch's teachers and the institute admin (freelancer: the teacher)."""
    r = db.get(ParentRequest, request_id)
    s = db.get(Student, r.student_id) if r else None
    if not r or not s:
        return
    what = "meeting request" if r.kind == "ptm" else "message"
    batch = f" ({s.batch.name})" if s.batch else ""
    msg = f"New parent {what} about {s.name}{batch}: {_clip(r.subject or r.body)}"
    title = f"New parent {what}: {s.name}"
    if s.institute_id:
        who = [(inapp.TEACHER, t) for t in _batch_teacher_ids(db, s.institute_id, s.batch_id)] + [(inapp.ADMIN, s.institute_id)]
        phones = _batch_teacher_phones(db, s.institute_id, s.batch_id) + [_institute_phone(db, s.institute_id)]
    else:
        t = db.get(Teacher, s.teacher_id) if s.teacher_id else None
        who = [(inapp.TEACHER, s.teacher_id)] if t else []
        phones = [t.phone if t else None]
    inapp.notify_people(db, who, "parent_request", title, f"{batch.strip()} {_clip(r.subject or r.body)}".strip())
    deliver(db, s.institute_id, phones, msg, "parent_request_staff")


@_run
def reply_sent(db, request_id: str, by_admin: bool):
    """Tell the parent about a reply; when the ADMIN replied, also tell the batch's teachers."""
    r = db.get(ParentRequest, request_id)
    s = db.get(Student, r.student_id) if r else None
    if not r or not s or not r.reply:
        return
    sender = "The institute" if by_admin else (db.get(Teacher, r.replied_by_teacher_id).name
                                               if r.replied_by_teacher_id and db.get(Teacher, r.replied_by_teacher_id) else "Your teacher")
    inapp.notify_people(db, [(inapp.PARENT, s.id)] if s.parent_pin_hash else [], "parent_reply",
                        f"{sender} replied", _clip(r.reply, 300))
    if by_admin and s.institute_id:
        inapp.notify_people(db, [(inapp.TEACHER, t) for t in _batch_teacher_ids(db, s.institute_id, s.batch_id)],
                            "admin_reply_staff", f"Institute admin replied to {s.name}'s parent", _clip(r.reply, 200))
    deliver(db, s.institute_id, [s.parent_phone], f"{sender} replied about {s.name}: {_clip(r.reply, 300)}", "parent_reply")
    if by_admin and s.institute_id:
        deliver(db, s.institute_id, _batch_teacher_phones(db, s.institute_id, s.batch_id),
                f"The institute admin replied to {s.name}'s parent: {_clip(r.reply, 200)}", "admin_reply_staff")


@_run
def admin_announcement_posted(db, announcement_id: str):
    """The admin posted a notice: tell the batch's teachers, or every teacher when it is institute-wide."""
    a = db.get(Announcement, announcement_id)
    if not a or not a.institute_id:
        return
    if a.batch_id:
        phones = _batch_teacher_phones(db, a.institute_id, a.batch_id)
        tids = _batch_teacher_ids(db, a.institute_id, a.batch_id)
        where = db.get(Batch, a.batch_id).name if db.get(Batch, a.batch_id) else "a batch"
    else:
        phones = [p for (p,) in db.query(Teacher.phone).filter(Teacher.institute_id == a.institute_id)]
        tids = [i for (i,) in db.query(Teacher.id).filter(Teacher.institute_id == a.institute_id)]
        where = "all batches"
    inapp.notify_people(db, [(inapp.TEACHER, t) for t in tids], "announcement_staff",
                        f"Institute notice ({where}): {a.title}", _clip(a.body, 300))
    deliver(db, a.institute_id, phones, f"Institute notice ({where}): {a.title}. {_clip(a.body, 200)}", "admin_announcement_staff")


@_run
def important_notice_posted(db, announcement_id: str):
    """An IMPORTANT notice also goes to the students' and parents' phones, one message per phone, each logged in
    notification_logs (that log is what quota / extra-message billing counts). Only when the account's phone
    switch is on; otherwise the in-app rows (written by the router) are all there is. Normal notices never get here."""
    a = db.get(Announcement, announcement_id)
    if not a or a.priority != "important":
        return
    if not phone_alerts_on(db, a.institute_id, a.teacher_id):
        return
    q = db.query(Student)
    if a.institute_id is not None:
        q = q.filter(Student.institute_id == a.institute_id)
    elif a.teacher_id is not None:
        q = q.filter(Student.institute_id.is_(None), Student.teacher_id == a.teacher_id)
    else:
        return
    if a.batch_id:
        q = q.filter(Student.batch_id == a.batch_id)
    phones = []
    for s in q.all():
        phones += [s.phone, s.parent_phone]
    deliver(db, a.institute_id, phones, f"Important notice: {a.title}. {_clip(a.body, 300)}", "important_notice")


@_run
def teacher_message_sent(db, message_id: str):
    """A teacher wrote to one parent. A parent WITH a login is told in-app (the router wrote that row) and gets no
    phone message. A parent without a login gets one by phone, but only when the phone switch is on."""
    from ..models import DirectMessage
    m = db.get(DirectMessage, message_id)
    s = db.get(Student, m.student_id) if m else None
    if not m or not s or s.parent_pin_hash or not s.parent_phone:
        return
    if not phone_alerts_on(db, m.institute_id, m.teacher_id):
        return
    t = db.get(Teacher, m.sender_teacher_id) if m.sender_teacher_id else None
    deliver(db, m.institute_id, [s.parent_phone],
            f"{t.name if t else 'Your teacher'} about {s.name}: {_clip(m.body, 300)}", "teacher_message")
