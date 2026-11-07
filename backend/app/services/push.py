"""Push notifications (Firebase Cloud Messaging) to the Android app.

Same rules as the WhatsApp/SMS notices: never in the request path, never raises. Push is an
EXTRA channel next to WhatsApp/SMS, not a replacement (a student who never installed the app
still gets the message), and it is free, so it is not gated by plan features.

Disabled (a quiet no-op) until FIREBASE_CREDENTIALS_FILE points at a service-account JSON.
"""
import logging
from typing import Iterable

from sqlalchemy.orm import Session

from ..database import settings
from ..models import DeviceToken

logger = logging.getLogger(__name__)

_app = None


def enabled() -> bool:
    return bool(settings.firebase_credentials_file)


def _messaging():
    """Lazy import + one-time init, so the app (and tests) run without firebase configured."""
    global _app
    import firebase_admin
    from firebase_admin import credentials, messaging

    if _app is None:
        _app = firebase_admin.initialize_app(credentials.Certificate(settings.firebase_credentials_file))
    return messaging


def tokens_for(db: Session, targets: Iterable[tuple[str, str]]) -> list[str]:
    out: list[str] = []
    for role, subject_id in set(targets):
        rows = db.query(DeviceToken).filter(DeviceToken.role == role, DeviceToken.subject_id == subject_id).all()
        out.extend(r.token for r in rows)
    return out


def send_to_tokens(db: Session, tokens: list[str], title: str, body: str, data: dict | None = None) -> int:
    """Send one notification to many devices. Returns how many were accepted. Tokens FCM says are
    dead (app uninstalled) are deleted so the table doesn't grow stale."""
    if not tokens or not enabled():
        return 0
    try:
        messaging = _messaging()
        sent = 0
        # FCM multicast limit is 500 per call.
        for i in range(0, len(tokens), 500):
            chunk = tokens[i:i + 500]
            msg = messaging.MulticastMessage(
                tokens=chunk,
                notification=messaging.Notification(title=title, body=body),
                data={k: str(v) for k, v in (data or {}).items()},
                android=messaging.AndroidConfig(priority="high"),
            )
            resp = messaging.send_each_for_multicast(msg)
            sent += resp.success_count
            dead = [
                chunk[j] for j, r in enumerate(resp.responses)
                if not r.success and isinstance(r.exception, (messaging.UnregisteredError, messaging.SenderIdMismatchError))
            ]
            if dead:
                db.query(DeviceToken).filter(DeviceToken.token.in_(dead)).delete(synchronize_session=False)
                db.commit()
        return sent
    except Exception:
        logger.exception("push send failed")
        return 0


def push_to_students(db: Session, student_ids: Iterable[str], title: str, body: str,
                     data: dict | None = None) -> int:
    """Push to each student's phone and their parent's phone (parent tokens are keyed by the child's id)."""
    ids = list(student_ids)
    targets = [("student", i) for i in ids] + [("parent", i) for i in ids]
    return send_to_tokens(db, tokens_for(db, targets), title, body, data)
