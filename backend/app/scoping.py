"""Every teacher-facing query on Student/Test/ClassSession needs the SAME scoping
rule, and getting it wrong silently leaks data across tenants rather than erroring -
see the migration 0008 docstring for the bug this closes. One function, used
everywhere, so the rule can't drift between routers again.

Institute-affiliated teachers (Teacher.institute_id is not None) share their
institute's data by design - that's a feature, not a bug: teammates see the same
roster/tests/classes. Independent teachers (Teacher.institute_id is None) have no
institute to share within, so they're scoped to rows they personally created
(teacher_id match) instead. Without the teacher_id branch, every independent
teacher on the platform would match the same `institute_id IS NULL` condition and
see each other's data.
"""
from fastapi import HTTPException
from sqlalchemy import and_


def owner_scope(model, teacher):
    """Returns a SQLAlchemy boolean expression to `.filter()` by. `model` must have
    both an `institute_id` and a `teacher_id` column (Student, Test, ClassSession).
    For FeeRecord (which only has student_id), apply this to the joined Student
    class instead, after `.join(FeeRecord.student)`."""
    if teacher.institute_id is not None:
        return model.institute_id == teacher.institute_id
    return and_(model.institute_id.is_(None), model.teacher_id == teacher.id)


def student_test_scope(model, student):
    """Mirror of owner_scope() for the student-facing side (list_available_tests):
    which Test rows can this student see. Institute-affiliated students share their
    institute's tests (institute_id match). A student belonging to an independent
    teacher has no institute, so they're scoped to that teacher's tests specifically
    (student.teacher_id match on the test) - not every independent teacher's tests
    platform-wide."""
    if student.institute_id is not None:
        return model.institute_id == student.institute_id
    return and_(model.institute_id.is_(None), model.teacher_id == student.teacher_id)


# ---------------------------------------------------------------------------------------
# Roles plan (HANDOFF "PLAN: roles and institute-teacher dashboard").
# An INSTITUTE TEACHER (Teacher.institute_id set) is limited to the batches the institute
# admin assigned them (TeacherBatchAssignment). A FREELANCE teacher (institute_id None) is
# unchanged. Every teacher-facing query uses teacher_scope() instead of owner_scope().
# ---------------------------------------------------------------------------------------
def is_institute_teacher(teacher) -> bool:
    return teacher.institute_id is not None


def assigned_batch_ids(db, teacher) -> list:
    from .models import TeacherBatchAssignment
    return [b for (b,) in db.query(TeacherBatchAssignment.batch_id)
            .filter(TeacherBatchAssignment.teacher_id == teacher.id).all()]


def teacher_scope(db, model, teacher):
    """Filter for Batch / Student / ClassSession / Test / Announcement rows this teacher may
    touch. Freelancer: exactly owner_scope(). Institute teacher: owner_scope() AND the row's
    batch is one they are assigned to (rows with no batch are admin-only). No assignments =
    sees nothing."""
    base = owner_scope(model, teacher)
    if not is_institute_teacher(teacher):
        return base
    col = model.id if model.__name__ == "Batch" else model.batch_id
    return and_(base, col.in_(assigned_batch_ids(db, teacher)))


def parent_request_scope(db, teacher):
    """Parent inbox is per-teacher: an institute teacher sees only requests from parents of
    students in their assigned batches; a freelancer sees their own students' parents."""
    from .models import ParentRequest, Student
    base = owner_scope(ParentRequest, teacher)
    if not is_institute_teacher(teacher):
        return base
    ids = assigned_batch_ids(db, teacher)
    in_my_batches = ParentRequest.student_id.in_(db.query(Student.id).filter(
        Student.institute_id == teacher.institute_id, Student.batch_id.in_(ids)))
    return and_(base, in_my_batches)


def forbid_institute_teacher(teacher, what: str = "This") -> None:
    """Money and structure belong to the institute admin (or to a freelancer for their own
    account). Raises 403 for a teacher who belongs to an institute."""
    if is_institute_teacher(teacher):
        raise HTTPException(status_code=403, detail=f"{what} is managed by your institute's admin")
