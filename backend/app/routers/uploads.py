from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Teacher, Student, Institute
from ..schemas import UploadOut
from ..auth import get_current_teacher, get_current_student, get_current_institute_admin
from ..services import storage
from ..services.storage import save_file, signed_url

router = APIRouter(prefix="/uploads", tags=["uploads"])

ALLOWED_CONTENT_TYPES = {"application/pdf", "image/png", "image/jpeg", "image/jpg"}
ALLOWED_IMAGE_TYPES = {"image/png", "image/jpeg", "image/jpg"}
MAX_FILE_SIZE_MB = 25
MAX_PHOTO_SIZE_MB = 5  # a profile photo has no business being 25MB


@router.get("/{name}", include_in_schema=False)
def get_upload(name: str, exp: str = "", sig: str = ""):
    """Serves a locally-stored file, but ONLY for a link signed by this API and not yet expired (see
    services/storage.py). There is no public directory listing or static mount any more. A missing
    signature, an expired or tampered one and a made-up file name are all the same refusal, so the response
    says nothing about which files exist. (With STORAGE_BACKEND=s3 no file is local, so this returns 404 and
    links go straight to the object store.)"""
    if not storage.verify_signed(name, exp, sig):
        raise HTTPException(status_code=403, detail="This link has expired or is not valid")
    path = storage.UPLOAD_DIR / name  # name already matched the strict uuid.ext pattern: no traversal possible
    if not path.is_file():
        raise HTTPException(status_code=404, detail="File not found")
    return FileResponse(
        path,
        media_type=storage.content_type_for(name),
        headers={
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, max-age=300",
            "Content-Disposition": "inline",
        },
    )


_MAGIC = {"pdf": (b"%PDF",), "image": (b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff")}


def _check_magic(contents: bytes, allow_pdf: bool) -> str:
    """The Content-Type header is whatever the client says it is; check the file's own first
    bytes so an HTML/script file renamed .pdf is rejected. Returns the extension the file must be
    stored under: derived from those bytes, NOT from the client's filename (a file called x.html that
    starts with %PDF used to be stored and served as HTML from the API origin)."""
    kinds = _MAGIC["image"] + (_MAGIC["pdf"] if allow_pdf else ())
    if not contents.startswith(kinds):
        raise HTTPException(status_code=400, detail="That file's contents don't match its type")
    if contents.startswith(_MAGIC["pdf"]):
        return ".pdf"
    if contents.startswith(b"\x89PNG"):
        return ".png"
    return ".jpg"


async def _read_and_validate_photo(file: UploadFile) -> tuple[bytes, str]:
    if file.content_type not in ALLOWED_IMAGE_TYPES:
        raise HTTPException(status_code=400, detail=f"Unsupported image type: {file.content_type}")
    contents = await file.read()
    if len(contents) > MAX_PHOTO_SIZE_MB * 1024 * 1024:
        raise HTTPException(status_code=400, detail=f"Photo exceeds {MAX_PHOTO_SIZE_MB}MB limit")
    ext = _check_magic(contents, allow_pdf=False)
    return contents, ext


@router.post("/test-document", response_model=UploadOut)
async def upload_test_document(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    teacher: Teacher = Depends(get_current_teacher),
):
    """Upload a PDF/image for a document_locked test. Returns a URL to pass as
    document_url in POST /tests/document."""
    if file.content_type not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(status_code=400, detail=f"Unsupported file type: {file.content_type}")

    contents = await file.read()
    if len(contents) > MAX_FILE_SIZE_MB * 1024 * 1024:
        raise HTTPException(status_code=400, detail=f"File exceeds {MAX_FILE_SIZE_MB}MB limit")
    ext = _check_magic(contents, allow_pdf=True)

    url = save_file(contents, f"upload{ext}")
    return UploadOut(url=url, filename=file.filename, signed_url=signed_url(url))


# ---------- Profile photos - one small endpoint per role, mirroring the rest of the
# app's per-role router split (get_current_teacher/get_current_student/
# get_current_institute_admin each need their own bearer-token scheme). All three
# just save the file and stamp photo_url straight onto the account - no separate
# "confirm" step, since a profile photo isn't sensitive enough to need one. ----------
@router.post("/profile-photo/teacher", response_model=UploadOut)
async def upload_teacher_photo(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    teacher: Teacher = Depends(get_current_teacher),
):
    contents, ext = await _read_and_validate_photo(file)
    url = save_file(contents, f"photo{ext}")
    teacher.photo_url = url
    db.commit()
    return UploadOut(url=url, filename=file.filename, signed_url=signed_url(url))


@router.post("/profile-photo/student", response_model=UploadOut)
async def upload_student_photo(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    student: Student = Depends(get_current_student),
):
    contents, ext = await _read_and_validate_photo(file)
    url = save_file(contents, f"photo{ext}")
    student.photo_url = url
    db.commit()
    return UploadOut(url=url, filename=file.filename, signed_url=signed_url(url))


@router.post("/profile-photo/institute", response_model=UploadOut)
async def upload_institute_photo(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    institute: Institute = Depends(get_current_institute_admin),
):
    contents, ext = await _read_and_validate_photo(file)
    url = save_file(contents, f"photo{ext}")
    institute.photo_url = url
    db.commit()
    return UploadOut(url=url, filename=file.filename, signed_url=signed_url(url))
