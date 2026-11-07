from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Batch, Teacher
from ..schemas import BatchCreate, BatchRename, BatchOut
from ..auth import get_current_teacher
from ..scoping import teacher_scope, forbid_institute_teacher
from ..services import batch_ops

router = APIRouter(prefix="/batches", tags=["batches"])


@router.get("", response_model=List[BatchOut])
def list_batches(db: Session = Depends(get_db), teacher: Teacher = Depends(get_current_teacher)):
    """Roles plan: an institute teacher sees ONLY their assigned batches (see scoping.teacher_scope).
    Every batch in this teacher's scope - the source of pickers on the Student,
    Test, and Schedule Class forms (they all reference batch_id now, not a free-text
    field). Institute-affiliated teachers see every batch their institute has created,
    even ones they aren't personally assigned to teach - TeacherBatchAssignment is a
    permission grant (can this teacher ADD STUDENTS to that batch), not a visibility
    filter on the batch list itself."""
    return db.query(Batch).filter(teacher_scope(db, Batch, teacher)).order_by(Batch.name).all()


@router.post("", response_model=BatchOut)
def create_batch(payload: BatchCreate, db: Session = Depends(get_db), teacher: Teacher = Depends(get_current_teacher)):
    forbid_institute_teacher(teacher, "Creating batches")
    existing = db.query(Batch).filter(
        teacher_scope(db, Batch, teacher), Batch.name.ilike(payload.name)
    ).first()
    if existing:
        raise HTTPException(status_code=400, detail=f'A batch named "{existing.name}" already exists')

    batch = Batch(institute_id=teacher.institute_id, teacher_id=teacher.id, name=payload.name)
    db.add(batch)
    db.commit()
    db.refresh(batch)
    return batch


@router.patch("/{batch_id}", response_model=BatchOut)
def rename_batch_route(batch_id: str, payload: BatchRename, db: Session = Depends(get_db), teacher: Teacher = Depends(get_current_teacher)):
    """Renaming here is exactly why batch became a real entity - this one edit now updates the
    name everywhere the batch is used (every student, test, and class session pointing at this
    batch_id) instead of needing a find-and-replace across four separate string columns."""
    forbid_institute_teacher(teacher, "Renaming batches")
    batch = db.query(Batch).filter(Batch.id == batch_id, teacher_scope(db, Batch, teacher)).first()
    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found")
    return batch_ops.rename_batch(db, batch, payload.name, teacher_scope(db, Batch, teacher))


@router.delete("/{batch_id}")
def delete_batch_route(batch_id: str, db: Session = Depends(get_db), teacher: Teacher = Depends(get_current_teacher)):
    """Rules live in services/batch_ops.delete_batch (shared with the institute-admin route)."""
    forbid_institute_teacher(teacher, "Deleting batches")
    batch = db.query(Batch).filter(Batch.id == batch_id, teacher_scope(db, Batch, teacher)).first()
    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found")
    batch_ops.delete_batch(db, batch)
    return {"status": "deleted"}
