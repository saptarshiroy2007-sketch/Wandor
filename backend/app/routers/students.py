import csv
import io
from typing import List
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Student, Teacher, Batch, TestAttempt, Test
from ..schemas import (
    StudentCreate, StudentOut, SetStudentPassword, SetParentPin, StudentBulkImportResult,
    StudentProfileUpdate, StudentUpdate, _profile_completion_pct, TestAttemptOut,
)
from ..auth import get_current_teacher, get_current_student, hash_password
from ..batch_utils import normalize_batch
from ..scoping import teacher_scope, parent_request_scope, forbid_institute_teacher, owner_scope, is_institute_teacher
from ..services import subscriptions as subs
from ..services import lockout
from .communications import announcements_for_student
from ..services.cleanup import delete_student as _delete_student
from ..schemas import normalize_phone, AnnouncementOut

router = APIRouter(prefix="/students", tags=["students"])


def _to_out(s: Student) -> StudentOut:
    return StudentOut(
        id=s.id, name=s.name, phone=s.phone, parent_phone=s.parent_phone,
        batch_id=s.batch_id, batch_name=s.batch.name if s.batch else None,
        has_login=s.hashed_password is not None,
        has_parent_login=s.parent_pin_hash is not None,
    )


def _validate_batch_ownership(teacher: Teacher, batch_id: str | None, db: Session) -> None:
    """A batch_id has to actually belong to this teacher's scope - without this check
    a teacher could point a student at some OTHER institute's/teacher's Batch row just
    by guessing or reusing an id, which owner_scope()'s read-side filtering wouldn't
    catch on write (this is a write, not a read)."""
    if batch_id is None:
        return
    batch = db.query(Batch).filter(Batch.id == batch_id, teacher_scope(db, Batch, teacher)).first()
    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found")


def _get_or_create_batch_by_name(db: Session, teacher: Teacher, raw_name: str | None) -> str | None:
    """Only used by the CSV bulk-import path below, where a human typed a batch NAME
    into a spreadsheet rather than picking an existing batch_id from a dropdown - the
    one place left in the app where a raw batch string still comes in over the wire.
    Case-insensitive match against this teacher's existing batches; creates a new
    Batch row if nothing matches, same as if they'd typed a new name into the "create
    batch" form."""
    name = normalize_batch(raw_name)
    if not name:
        return None
    existing = db.query(Batch).filter(teacher_scope(db, Batch, teacher), Batch.name.ilike(name)).first()
    if existing:
        return existing.id
    batch = Batch(institute_id=teacher.institute_id, teacher_id=teacher.id, name=name)
    db.add(batch)
    db.flush()  # need the id before we can point a Student at it, without committing yet
    return batch.id


@router.post("", response_model=StudentOut)
def create_student(
    payload: StudentCreate,
    db: Session = Depends(get_db),
    teacher: Teacher = Depends(get_current_teacher),
):
    forbid_institute_teacher(teacher, "Adding students")  # roles plan: institute admin owns the roster
    _validate_batch_ownership(teacher, payload.batch_id, db)

    existing = db.query(Student).filter(
        teacher_scope(db, Student, teacher), Student.phone == payload.phone
    ).first()
    if existing:
        raise HTTPException(status_code=400, detail="A student with this phone number already exists in your roster")

    subs.assert_can_add_students(db, subs.owner_for_teacher(teacher))

    student = Student(
        institute_id=teacher.institute_id,
        teacher_id=teacher.id,  # only load-bearing when institute_id is None - see app/scoping.py
        name=payload.name,
        phone=payload.phone,
        parent_phone=payload.parent_phone,
        batch_id=payload.batch_id,
        hashed_password=hash_password(payload.password),
    )
    db.add(student)
    db.commit()
    db.refresh(student)
    return _to_out(student)


@router.get("", response_model=List[StudentOut])
def list_students(
    batch_id: str | None = None,
    db: Session = Depends(get_db),
    teacher: Teacher = Depends(get_current_teacher),
):
    q = db.query(Student).filter(teacher_scope(db, Student, teacher))
    if batch_id:
        q = q.filter(Student.batch_id == batch_id)
    return [_to_out(s) for s in q.all()]


# ---------- Student self-service (My Profile) - registered BEFORE /{student_id}
# below on purpose. FastAPI/Starlette matches routes in declaration order, and "me"
# would otherwise get swallowed by the {student_id} path parameter (which matches
# any string, including literally "me") if that route were declared first. ----------
@router.get("/me", response_model=StudentOut)
def get_my_profile(student: Student = Depends(get_current_student)):
    out = _to_out(student)
    out.profile_completion_pct = _profile_completion_pct(student.bio, student.photo_url, student.email)
    return out


@router.patch("/me", response_model=StudentOut)
def update_my_profile(
    payload: StudentProfileUpdate,
    db: Session = Depends(get_db),
    student: Student = Depends(get_current_student),
):
    """Same partial-update semantics as the teacher/institute profile endpoints -
    only fields actually sent get changed, everything else is left as-is."""
    if payload.name is not None:
        student.name = payload.name
    if payload.bio is not None:
        student.bio = payload.bio
    if payload.email is not None:
        student.email = payload.email
    db.commit()
    db.refresh(student)
    out = _to_out(student)
    out.profile_completion_pct = _profile_completion_pct(student.bio, student.photo_url, student.email)
    return out


@router.get("/{student_id}", response_model=StudentOut)
def get_student(
    student_id: str,
    db: Session = Depends(get_db),
    teacher: Teacher = Depends(get_current_teacher),
):
    student = db.query(Student).filter(
        Student.id == student_id, teacher_scope(db, Student, teacher)
    ).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")
    return _to_out(student)


@router.patch("/{student_id}", response_model=StudentOut)
def update_student(
    student_id: str,
    payload: StudentUpdate,
    db: Session = Depends(get_db),
    teacher: Teacher = Depends(get_current_teacher),
):
    """Teacher edit of a student. Only fields that are SENT change; null clears parent_phone /
    batch_id. A freelancer may change name, phone, parent_phone and batch. An institute teacher
    may fix name and parent_phone for students in their assigned batches; the student's phone
    (their login) and batch (structure) stay with the institute admin -> 403."""
    student = db.query(Student).filter(
        Student.id == student_id, teacher_scope(db, Student, teacher)
    ).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")  # out-of-scope = 404, no leak

    sent = payload.model_fields_set
    if is_institute_teacher(teacher) and sent & {"phone", "batch_id"}:
        raise HTTPException(status_code=403,
                            detail="A student's phone and batch are managed by your institute's admin")
    if "name" in sent:
        if payload.name is None:
            raise HTTPException(status_code=422, detail="Name can't be empty")
        student.name = payload.name
    if "phone" in sent:
        if payload.phone is None:
            raise HTTPException(status_code=422, detail="Phone can't be empty")
        clash = db.query(Student.id).filter(
            owner_scope(Student, teacher), Student.phone == payload.phone, Student.id != student.id).first()
        if clash:
            raise HTTPException(status_code=400, detail="A student with this phone number already exists in your roster")
        student.phone = payload.phone
    if "parent_phone" in sent:
        student.parent_phone = payload.parent_phone  # None clears it
    if "batch_id" in sent:
        _validate_batch_ownership(teacher, payload.batch_id, db)
        student.batch_id = payload.batch_id or None
    db.commit()
    db.refresh(student)
    return _to_out(student)


@router.get("/{student_id}/tests", response_model=List[TestAttemptOut])
def student_test_results(
    student_id: str,
    db: Session = Depends(get_db),
    teacher: Teacher = Depends(get_current_teacher),
):
    """A teacher's view of one student's submitted tests (powers the student detail panel).
    Same scoping as every other student route: another institute's / another teacher's student is a 404."""
    student = db.query(Student).filter(
        Student.id == student_id, teacher_scope(db, Student, teacher)
    ).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")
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


@router.get("/me/announcements", response_model=List[AnnouncementOut])
def my_announcements(
    db: Session = Depends(get_db),
    student: Student = Depends(get_current_student),
):
    """Notices from the student's teacher/institute: ones for everyone plus ones for their batch
    (the same list their parent sees)."""
    return announcements_for_student(db, student)


@router.post("/{student_id}/set-password")
def set_student_password(
    student_id: str,
    payload: SetStudentPassword,
    db: Session = Depends(get_db),
    teacher: Teacher = Depends(get_current_teacher),
):
    """Lets a teacher reset a student's login PIN, or activate login for a student
    who was added before this feature existed (hashed_password was null)."""
    student = db.query(Student).filter(
        Student.id == student_id, teacher_scope(db, Student, teacher)
    ).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")

    student.hashed_password = hash_password(payload.password)
    lockout.clear_student(db, student.phone)  # a reset also lifts any wrong-guess lock
    db.commit()
    return {"status": "password updated"}


@router.post("/{student_id}/set-parent-pin")
def set_parent_pin(
    student_id: str,
    payload: SetParentPin,
    db: Session = Depends(get_db),
    teacher: Teacher = Depends(get_current_teacher),
):
    """Activates (or resets) the read-only parent-view login for this student's parent.
    Separate PIN from the student's own login, on purpose - parents and kids shouldn't
    share a credential, and a kid changing their PIN shouldn't lock a parent out."""
    student = db.query(Student).filter(
        Student.id == student_id, teacher_scope(db, Student, teacher)
    ).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")

    student.parent_pin_hash = hash_password(payload.pin)
    lockout.clear_student(db, student.phone)  # a reset also lifts any wrong-guess lock
    db.commit()
    return {"status": "parent pin updated"}


@router.post("/bulk-import", response_model=StudentBulkImportResult)
async def bulk_import_students(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    teacher: Teacher = Depends(get_current_teacher),
):
    """CSV columns: name, phone, parent_phone (optional), batch (optional - a NAME,
    resolved or created via _get_or_create_batch_by_name), password (optional -
    defaults to last 4 digits of phone if blank). Dedupes against existing students
    in this institute AND within the same file (by phone). Never partially fails -
    bad rows are skipped and reported, good rows still get created."""
    forbid_institute_teacher(teacher, "Importing students")
    if file.content_type not in ("text/csv", "application/vnd.ms-excel", "application/octet-stream", "text/plain"):
        raise HTTPException(status_code=400, detail=f"Expected a CSV file, got {file.content_type}")

    raw = await file.read()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(status_code=400, detail="File isn't valid UTF-8 text")

    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames is None:
        raise HTTPException(status_code=400, detail="CSV has no header row")
    required_cols = {"name", "phone"}
    missing_cols = required_cols - {c.strip().lower() for c in reader.fieldnames}
    if missing_cols:
        raise HTTPException(status_code=400, detail=f"CSV missing required column(s): {', '.join(missing_cols)}")

    existing_phones = {
        p for (p,) in db.query(Student.phone).filter(teacher_scope(db, Student, teacher)).all()
    }
    seen_in_file = set()
    # Plan cap: rows past the remaining room are skipped and reported like any other
    # bad row (this endpoint never partially fails) rather than rejecting the whole file.
    room = subs.student_capacity(db, subs.owner_for_teacher(teacher))
    created: List[Student] = []
    skipped = []
    total_rows = 0

    for i, row in enumerate(reader, start=2):  # row 1 is the header
        total_rows += 1
        row = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
        name = row.get("name", "")[:120]
        try:
            phone = normalize_phone(row.get("phone", "")) if row.get("phone") else ""
        except ValueError:
            skipped.append({"row": i, "phone": row.get("phone", ""), "reason": "invalid phone number"})
            continue
        if row.get("parent_phone"):
            try:
                row["parent_phone"] = normalize_phone(row["parent_phone"])
            except ValueError:
                row["parent_phone"] = ""

        if not name or not phone:
            skipped.append({"row": i, "phone": phone, "reason": "missing name or phone"})
            continue
        if phone in existing_phones:
            skipped.append({"row": i, "phone": phone, "reason": "already exists in your institute"})
            continue
        if phone in seen_in_file:
            skipped.append({"row": i, "phone": phone, "reason": "duplicate phone within this file"})
            continue

        if room is not None and len(created) >= room:
            skipped.append({"row": i, "phone": phone,
                            "reason": "student limit for your plan reached - upgrade in Billing to add more"})
            continue

        batch_id = _get_or_create_batch_by_name(db, teacher, row.get("batch") or None)
        try:
            _assert_can_add_to_batch(teacher, batch_id, db)
        except HTTPException as exc:
            skipped.append({"row": i, "phone": phone, "reason": exc.detail})
            continue

        password = row.get("password") or phone[-4:]
        if len(password) < 4:
            skipped.append({"row": i, "phone": phone, "reason": "password/PIN must be at least 4 characters"})
            continue
        student = Student(
            institute_id=teacher.institute_id,
            teacher_id=teacher.id,
            name=name,
            phone=phone,
            parent_phone=row.get("parent_phone") or None,
            batch_id=batch_id,
            hashed_password=hash_password(password),
        )
        db.add(student)
        created.append(student)
        seen_in_file.add(phone)

    db.commit()
    for s in created:
        db.refresh(s)

    return StudentBulkImportResult(
        created=[_to_out(s) for s in created],
        skipped=skipped,
        total_rows=total_rows,
        created_count=len(created),
        skipped_count=len(skipped),
    )


@router.delete("/{student_id}")
def delete_student(
    student_id: str,
    db: Session = Depends(get_db),
    teacher: Teacher = Depends(get_current_teacher),
):
    forbid_institute_teacher(teacher, "Removing students")
    student = db.query(Student).filter(
        Student.id == student_id, teacher_scope(db, Student, teacher)
    ).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")

    _delete_student(db, student)
    db.commit()
    return {"status": "deleted"}
