from collections.abc import Callable
import logging
from typing import Any

import httpx
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import User, UserProfile, UserRole
from app.security import ClerkAuthError, VerifiedClerkClaims, verify_clerk_jwt
from app.services.audit import record_audit_event

logger = logging.getLogger(__name__)


def _extract_bearer_token(request: Request) -> str | None:
    auth_header = request.headers.get("Authorization")
    if auth_header:
        parts = auth_header.strip().split(" ", 1)
        if len(parts) == 2 and parts[0].lower() == "bearer" and parts[1].strip():
            return parts[1].strip()
    # Clerk browser SDK also sets __session cookie on same-origin setups
    session_cookie = request.cookies.get("__session")
    if session_cookie and session_cookie.strip():
        return session_cookie.strip()
    return None


def _fetch_clerk_user_profile(clerk_user_id: str) -> dict[str, Any] | None:
    settings = get_settings()
    if not settings.clerk_secret_key.strip():
        return None
    try:
        with httpx.Client(timeout=8.0) as client:
            resp = client.get(
                f"https://api.clerk.com/v1/users/{clerk_user_id}",
                headers={"Authorization": f"Bearer {settings.clerk_secret_key.strip()}"},
            )
            if resp.status_code != 200:
                return None
            return resp.json()
    except httpx.HTTPError:
        return None


def _extract_primary_email_from_clerk_payload(payload: dict[str, Any]) -> str | None:
    primary_id = payload.get("primary_email_address_id")
    addresses = payload.get("email_addresses") or []
    for item in addresses:
        if isinstance(item, dict) and item.get("id") == primary_id and item.get("email_address"):
            return str(item["email_address"]).strip().lower()
    for item in addresses:
        if isinstance(item, dict) and item.get("email_address"):
            return str(item["email_address"]).strip().lower()
    return None


def _extract_display_name_from_clerk_payload(payload: dict[str, Any]) -> str | None:
    first = (payload.get("first_name") or "").strip()
    last = (payload.get("last_name") or "").strip()
    full = f"{first} {last}".strip()
    if full:
        return full[:120]
    username = (payload.get("username") or "").strip()
    return username[:120] if username else None


def sync_clerk_user(
    db: Session,
    *,
    clerk_user_id: str,
    email: str | None = None,
    display_name: str | None = None,
    avatar_url: str | None = None,
    role_override: UserRole | None = None,
    fetch_missing_from_clerk_api: bool = True,
) -> User:
    user = db.scalar(select(User).where(User.clerk_user_id == clerk_user_id))

    if user is None and (not email or not display_name) and fetch_missing_from_clerk_api:
        clerk_payload = _fetch_clerk_user_profile(clerk_user_id)
        if clerk_payload:
            email = email or _extract_primary_email_from_clerk_payload(clerk_payload)
            display_name = display_name or _extract_display_name_from_clerk_payload(clerk_payload)
            avatar_url = avatar_url or clerk_payload.get("image_url")

    normalized_email = email.strip().lower() if email else None

    # Link pre-existing Phase 1 account by email if it has no clerk_user_id yet, preserving profile & locations.
    if user is None and normalized_email:
        existing_by_email = db.scalar(select(User).where(User.email == normalized_email))
        if existing_by_email and existing_by_email.clerk_user_id is None:
            existing_by_email.clerk_user_id = clerk_user_id
            user = existing_by_email

    if user is None:
        user = User(
            clerk_user_id=clerk_user_id,
            email=normalized_email,
            role=role_override or UserRole.citizen,
            is_active=True,
        )
        user.profile = UserProfile(
            display_name=display_name[:120] if display_name else None,
            preferred_language="ur",
            avatar_url=avatar_url[:500] if avatar_url else None,
        )
        db.add(user)
        try:
            db.flush()
            record_audit_event(
                db,
                "auth.user_synced",
                user_id=user.id,
                resource_type="user",
                resource_id=str(user.id),
                metadata={"action": "created"},
            )
            db.commit()
            db.refresh(user)
            return user
        except IntegrityError:
            db.rollback()
            user = db.scalar(select(User).where(User.clerk_user_id == clerk_user_id))
            if user is None:
                raise

    changed = False
    if normalized_email and user.email != normalized_email:
        user.email = normalized_email
        changed = True
    if role_override is not None and user.role != role_override:
        user.role = role_override
        changed = True
    if user.profile is None:
        user.profile = UserProfile(
            display_name=display_name[:120] if display_name else None,
            preferred_language="ur",
            avatar_url=avatar_url[:500] if avatar_url else None,
        )
        changed = True
    else:
        if display_name and not user.profile.display_name:
            user.profile.display_name = display_name[:120]
            changed = True
        if avatar_url and user.profile.avatar_url != avatar_url[:500]:
            user.profile.avatar_url = avatar_url[:500]
            changed = True

    if changed:
        db.commit()
        db.refresh(user)
    return user


def verify_request_claims(request: Request) -> VerifiedClerkClaims:
    token = _extract_bearer_token(request)
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
    try:
        return verify_clerk_jwt(token)
    except ClerkAuthError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc


def current_user(
    claims: VerifiedClerkClaims = Depends(verify_request_claims),
    db: Session = Depends(get_db),
) -> User:
    user = sync_clerk_user(
        db,
        clerk_user_id=claims.clerk_user_id,
        email=claims.email,
        display_name=claims.display_name,
        avatar_url=claims.avatar_url,
    )
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is inactive")
    return user


def require_roles(*allowed_roles: UserRole) -> Callable[[User], User]:
    def _role_guard(user: User = Depends(current_user)) -> User:
        if user.role not in allowed_roles:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions")
        return user

    return _role_guard
