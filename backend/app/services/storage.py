"""
File storage for uploaded test papers and profile photos.

PRIVACY MODEL (read this before changing anything):
  - The database stores a plain reference, "/uploads/<uuid>.<pdf|png|jpg>", on BOTH backends. It is never a
    public URL, so nothing in the database (or a backup of it) is a working link.
  - A link that actually opens the file is made on the way OUT of the API by signed_url(): it expires after
    UPLOAD_URL_TTL_SECONDS (default 1 hour). The API only produces one while serving a record the caller is
    already allowed to see (a student starting a test they may take, a user viewing their own profile).
  - local backend: the signed link points back at this API (GET /uploads/<name>?exp=..&sig=.. in
    routers/uploads.py), where the HMAC signature and expiry are checked.
  - s3 backend: the signed link is a presigned GET URL from the object store. The bucket must be PRIVATE.

Two backends:
  - "local"  (default): saves to disk under UPLOAD_DIR. Fine for dev. NOT for production: most hosts wipe the
             disk on every redeploy, and several instances wouldn't share it.
  - "s3":    any S3-compatible object storage (Supabase Storage, Cloudflare R2, Backblaze B2, AWS S3).
             Set STORAGE_BACKEND=s3 and the S3_* / AWS_* env vars (see .env.example).

Swap backends via .env only - routers/uploads.py never needs to change.
"""
import hashlib
import hmac
import re
import time
import uuid
from pathlib import Path
from typing import Optional

from ..database import settings

UPLOAD_DIR = Path(settings.upload_dir)

PREFIX = "/uploads/"
# The only file names we ever create (uuid + an extension picked from the file's own bytes). Anything else is
# refused before it can reach the disk, so there is nothing for a path-traversal trick to work with.
NAME_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\.(pdf|png|jpg)$")
CONTENT_TYPES = {".pdf": "application/pdf", ".png": "image/png", ".jpg": "image/jpeg"}


def content_type_for(name: str) -> str:
    return CONTENT_TYPES.get(Path(name).suffix.lower(), "application/octet-stream")


# ---------------- saving ----------------
def _new_name(filename: str) -> str:
    ext = Path(filename).suffix.lower()
    if ext not in CONTENT_TYPES:
        raise ValueError(f"Refusing to store a {ext or 'extension-less'} file")
    return f"{uuid.uuid4()}{ext}"


def _local_save(file_bytes: bytes, filename: str) -> str:
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    name = _new_name(filename)
    with open(UPLOAD_DIR / name, "wb") as f:
        f.write(file_bytes)
    return f"{PREFIX}{name}"


def _s3_client():
    import boto3  # imported lazily so local dev doesn't need boto3 configured
    from botocore.config import Config

    return boto3.client(
        "s3",
        endpoint_url=settings.s3_endpoint_url or None,  # None = real AWS; set this for Supabase/R2/B2
        region_name=settings.s3_region or None,
        aws_access_key_id=settings.aws_access_key_id,
        aws_secret_access_key=settings.aws_secret_access_key,
        # SigV4 + path-style addressing is what Supabase Storage and most S3-compatible stores expect.
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
    )


def _s3_save(file_bytes: bytes, filename: str) -> str:
    name = _new_name(filename)
    # No ACL: the object stays private to the bucket owner. It is only ever read through a presigned URL.
    _s3_client().put_object(
        Bucket=settings.s3_bucket, Key=name, Body=file_bytes, ContentType=content_type_for(name),
    )
    return f"{PREFIX}{name}"


def save_file(file_bytes: bytes, filename: str) -> str:
    """Stores the bytes and returns the plain reference to keep in the database (NOT a working link)."""
    if settings.storage_backend == "s3":
        return _s3_save(file_bytes, filename)
    return _local_save(file_bytes, filename)


# ---------------- handing out links ----------------
def _secret() -> bytes:
    # Derived from the JWT secret with a label, so a signed file link can never double as anything else.
    return hashlib.sha256(f"wandor-upload-links:{settings.jwt_secret}".encode()).digest()


def _sig(name: str, exp: int) -> str:
    return hmac.new(_secret(), f"{name}|{exp}".encode(), hashlib.sha256).hexdigest()


def verify_signed(name: str, exp: str | int, sig: str) -> bool:
    """True only for a file name we could have created, an unexpired timestamp, and a matching signature."""
    if not NAME_RE.match(name or ""):
        return False
    try:
        exp_i = int(exp)
    except (TypeError, ValueError):
        return False
    if exp_i < time.time():
        return False
    return hmac.compare_digest(_sig(name, exp_i), sig or "")


def stored_ref(url: Optional[str]) -> Optional[str]:
    """What belongs in the database for an uploaded file: '/uploads/<name>' with any ?exp=&sig= removed.
    Anything that isn't one of our own references (an external http(s) link) is returned as it was."""
    if url and url.startswith(PREFIX):
        return url.split("?", 1)[0]
    return url


def signed_url(stored: Optional[str]) -> Optional[str]:
    """Turns a stored reference into a link that works for settings.upload_url_ttl_seconds, then stops.
    External links and empty values pass through untouched. Safe to call on every output."""
    if not stored or not stored.startswith(PREFIX):
        return stored
    name = stored_ref(stored)[len(PREFIX):]
    if not NAME_RE.match(name):
        return stored  # not something we made; it will simply 404/403 when fetched
    ttl = int(settings.upload_url_ttl_seconds)
    if settings.storage_backend == "s3":
        return _s3_client().generate_presigned_url(
            "get_object",
            Params={"Bucket": settings.s3_bucket, "Key": name,
                    "ResponseContentType": content_type_for(name), "ResponseContentDisposition": "inline"},
            ExpiresIn=ttl,
        )
    exp = int(time.time()) + ttl
    return f"{PREFIX}{name}?exp={exp}&sig={_sig(name, exp)}"
