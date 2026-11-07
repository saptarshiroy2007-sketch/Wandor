"""Register / unregister a phone for push notifications. Any logged-in role except platform admin."""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..auth import _decode, oauth2_scheme
from ..database import get_db
from ..models import DeviceToken

router = APIRouter(prefix="/devices", tags=["devices"])

PUSH_ROLES = {"teacher", "student", "parent", "institute_admin"}


class DeviceIn(BaseModel):
    token: str = Field(min_length=20, max_length=4096)
    platform: str = "android"


def _who(token: str = Depends(oauth2_scheme)) -> tuple[str, str]:
    payload = _decode(token)
    role = payload.get("role")
    if role not in PUSH_ROLES:
        raise HTTPException(status_code=403, detail="This account type does not receive push notifications")
    return role, payload["sub"]


@router.post("/register", status_code=204)
def register(payload: DeviceIn, who: tuple[str, str] = Depends(_who), db: Session = Depends(get_db)):
    role, subject_id = who
    now = datetime.utcnow()
    row = db.query(DeviceToken).filter(DeviceToken.token == payload.token).first()
    if row:
        # Same handset, possibly a different person now: move it.
        row.role, row.subject_id, row.platform, row.last_seen_at = role, subject_id, payload.platform, now
    else:
        db.add(DeviceToken(role=role, subject_id=subject_id, token=payload.token, platform=payload.platform))
    db.commit()


@router.post("/unregister", status_code=204)
def unregister(payload: DeviceIn, who: tuple[str, str] = Depends(_who), db: Session = Depends(get_db)):
    """Called on logout. Only removes the token if it belongs to the caller."""
    role, subject_id = who
    db.query(DeviceToken).filter(
        DeviceToken.token == payload.token, DeviceToken.role == role, DeviceToken.subject_id == subject_id
    ).delete(synchronize_session=False)
    db.commit()
