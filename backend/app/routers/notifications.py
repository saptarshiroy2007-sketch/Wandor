"""In-app notification centre: the bell. One router for every login role (teacher, student, parent,
institute admin); each caller only ever touches rows addressed to their own (role, id), so there is
no cross-tenant path: another person's notification id is simply a 404."""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..auth import get_inbox_actor
from ..database import get_db
from ..models import Notification
from ..schemas import NotificationList, NotificationOut, UnreadCount
from ..timeutil import utcnow

router = APIRouter(prefix="/notifications", tags=["notifications"])


def _mine(db: Session, actor: tuple[str, str]):
    role, rid = actor
    return db.query(Notification).filter(Notification.recipient_role == role, Notification.recipient_id == rid)


def _out(n: Notification) -> NotificationOut:
    return NotificationOut(id=n.id, kind=n.kind, title=n.title, body=n.body, link=n.link,
                           created_at=n.created_at, is_read=n.read_at is not None)


def _unread(db: Session, actor) -> int:
    return _mine(db, actor).filter(Notification.read_at.is_(None)).count()


@router.get("", response_model=NotificationList)
def list_notifications(
    limit: int = Query(default=30, ge=1, le=100),
    unread_only: bool = False,
    db: Session = Depends(get_db),
    actor: tuple[str, str] = Depends(get_inbox_actor),
):
    q = _mine(db, actor)
    if unread_only:
        q = q.filter(Notification.read_at.is_(None))
    rows = q.order_by(Notification.created_at.desc(), Notification.id).limit(limit).all()
    return NotificationList(items=[_out(n) for n in rows], unread_count=_unread(db, actor))


@router.get("/unread-count", response_model=UnreadCount)
def unread_count(db: Session = Depends(get_db), actor: tuple[str, str] = Depends(get_inbox_actor)):
    """Cheap one-number call the bell polls."""
    return UnreadCount(unread_count=_unread(db, actor))


@router.post("/read-all", response_model=UnreadCount)
def mark_all_read(db: Session = Depends(get_db), actor: tuple[str, str] = Depends(get_inbox_actor)):
    _mine(db, actor).filter(Notification.read_at.is_(None)).update(
        {Notification.read_at: utcnow()}, synchronize_session=False)
    db.commit()
    return UnreadCount(unread_count=0)


@router.post("/{notification_id}/read", response_model=NotificationOut)
def mark_read(notification_id: str, db: Session = Depends(get_db),
              actor: tuple[str, str] = Depends(get_inbox_actor)):
    """Idempotent: marking an already-read notification keeps its original read time."""
    n = _mine(db, actor).filter(Notification.id == notification_id).first()
    if not n:
        raise HTTPException(status_code=404, detail="Notification not found")
    if n.read_at is None:
        n.read_at = utcnow()
        db.commit()
        db.refresh(n)
    return _out(n)
