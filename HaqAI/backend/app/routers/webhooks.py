import logging

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import (
    _extract_display_name_from_clerk_payload,
    _extract_primary_email_from_clerk_payload,
    sync_clerk_user,
)
from app.models import User, UserRole
from app.security import ClerkAuthError, verify_clerk_webhook_signature
from app.services.audit import record_audit_event

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/webhooks", tags=["webhooks"])


def _parse_role_from_metadata(data: dict) -> UserRole | None:
    public_meta = data.get("public_metadata") or {}
    raw_role = public_meta.get("role")
    if isinstance(raw_role, str):
        try:
            return UserRole(raw_role.strip().lower())
        except ValueError:
            return None
    return None


@router.post("/clerk")
async def clerk_webhook(request: Request, db: Session = Depends(get_db)) -> dict[str, str]:
    payload_bytes = await request.body()
    try:
        event = verify_clerk_webhook_signature(payload_bytes, dict(request.headers))
    except ClerkAuthError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    event_type = str(event.get("type") or "")
    data = event.get("data") or {}
    clerk_user_id = str(data.get("id") or "").strip()

    if event_type in ("user.created", "user.updated") and clerk_user_id:
        email = _extract_primary_email_from_clerk_payload(data)
        display_name = _extract_display_name_from_clerk_payload(data)
        avatar_url = data.get("image_url")
        role_override = _parse_role_from_metadata(data)
        user = sync_clerk_user(
            db,
            clerk_user_id=clerk_user_id,
            email=email,
            display_name=display_name,
            avatar_url=avatar_url if isinstance(avatar_url, str) else None,
            role_override=role_override,
            fetch_missing_from_clerk_api=False,
        )
        record_audit_event(
            db,
            "webhook.clerk_processed",
            user_id=user.id,
            resource_type="user",
            resource_id=str(user.id),
            metadata={"event_type": event_type},
        )
        db.commit()
    elif event_type == "user.deleted" and clerk_user_id:
        user = db.scalar(select(User).where(User.clerk_user_id == clerk_user_id))
        if user:
            user.is_active = False
            record_audit_event(
                db,
                "webhook.clerk_processed",
                user_id=user.id,
                resource_type="user",
                resource_id=str(user.id),
                metadata={"event_type": event_type},
            )
            db.commit()

    return {"status": "processed", "event_type": event_type}
