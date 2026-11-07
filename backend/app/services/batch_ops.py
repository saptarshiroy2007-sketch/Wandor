"""Batch rename / delete rules, shared by the teacher routes (routers/batches.py) and the
institute-admin routes (routers/institute.py) so the two cannot drift apart.

Callers do the permission check and the scoped lookup (a freelancer's batch via
teacher_scope, an institute's batch via Batch.institute_id); these helpers only apply the rule.
"""
from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..models import Announcement, Batch, ClassSession, Student, TeacherBatchAssignment, Test


def rename_batch(db: Session, batch: Batch, name: str, scope) -> Batch:
    """`scope` is the caller's SQLAlchemy filter for "batches in the same owner's world", so a
    name only has to be unique among that owner's own batches."""
    clash = db.query(Batch).filter(scope, Batch.name.ilike(name), Batch.id != batch.id).first()
    if clash:
        raise HTTPException(status_code=400, detail=f'A batch named "{clash.name}" already exists')
    batch.name = name
    db.commit()
    db.refresh(batch)
    return batch


def delete_batch(db: Session, batch: Batch) -> None:
    """Blocked (409) while any class session, past or scheduled, still references the batch:
    class_sessions.batch_id is NOT NULL, so deleting would orphan real class history or silently
    cascade-delete it. Students and tests are NOT blocking (their batch_id is nullable), they go
    back to "no batch". Teacher batch grants and notices written for this batch only are removed:
    a notice for a batch that no longer exists must not turn into an all-batches notice."""
    class_count = db.query(ClassSession).filter(ClassSession.batch_id == batch.id).count()
    if class_count:
        raise HTTPException(
            status_code=409,
            detail=f"Can't delete - {class_count} class session(s) still use this batch. Cancel or reassign them first.",
        )
    db.query(Student).filter(Student.batch_id == batch.id).update({"batch_id": None})
    db.query(Test).filter(Test.batch_id == batch.id).update({"batch_id": None})
    db.query(TeacherBatchAssignment).filter(TeacherBatchAssignment.batch_id == batch.id).delete()
    db.query(Announcement).filter(Announcement.batch_id == batch.id).delete()
    db.delete(batch)
    db.commit()
