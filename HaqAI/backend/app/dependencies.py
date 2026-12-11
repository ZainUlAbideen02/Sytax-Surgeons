from collections.abc import Callable
import logging

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.account_deletion_models import AccountDeletionRequest
from app.config import get_settings
from app.database import get_db
from app.models import User, UserProfile, UserRole
from app.security import (
    SupabaseAuthError,
    SupabaseAuthUnavailable,
    SupabaseAuthUser,
    VerifiedSupabaseClaims,
    fetch_supabase_auth_user,
    verify_supabase_access_token,
)
from app.services.account_deletion import supabase_user_id_hash
from app.services.audit import record_audit_event

logger = logging.getLogger(__name__)


def _extract_bearer_token(request: Request) -> str | None:
    """Only an explicit Bearer access token is accepted for API authentication."""
    auth_header = request.headers.get("Authorization", "")
    parts = auth_header.strip().split(" ", 1)
    if len(parts) == 2 and parts[0].lower() == "bearer" and parts[1].strip():
        return parts[1].strip()
    return None


def _normalized_email(email: str | None) -> str | None:
    return email.strip().lower() if isinstance(email, str) and email.strip() else None


def _profile_for_claims(claims: VerifiedSupabaseClaims) -> UserProfile:
    return UserProfile(
        display_name=claims.display_name[:120] if claims.display_name else None,
        preferred_language="ur",
        avatar_url=claims.avatar_url[:500] if claims.avatar_url else None,
    )


def _auth_user_for_link(
    claims: VerifiedSupabaseClaims,
    access_token: str,
    auth_user: SupabaseAuthUser | None,
) -> SupabaseAuthUser:
    confirmed_user = auth_user or fetch_supabase_auth_user(access_token)
    if confirmed_user.id != claims.supabase_user_id:
        raise SupabaseAuthError("Supabase Auth returned a different user identity")
    return confirmed_user


def sync_supabase_user(
    db: Session,
    *,
    claims: VerifiedSupabaseClaims,
    access_token: str,
) -> User:
    """Resolve a verified Supabase identity to an app account, preserving legacy data."""
    user = db.scalar(select(User).where(User.supabase_user_id == claims.supabase_user_id))
    if user is not None:
        changed = False
        if user.profile is None:
            user.profile = _profile_for_claims(claims)
            changed = True
        else:
            if claims.display_name and not user.profile.display_name:
                user.profile.display_name = claims.display_name[:120]
                changed = True
            if claims.avatar_url and not user.profile.avatar_url:
                user.profile.avatar_url = claims.avatar_url[:500]
                changed = True
        if changed:
            db.commit()
            db.refresh(user)
        return user
    candidate_email = _normalized_email(claims.email)
    legacy_user = None
    confirmed_auth_user = claims.auth_user
    if candidate_email:
        legacy_user = db.scalar(select(User).where(User.email == candidate_email))
        if legacy_user is not None:
            # Email in a signed JWT is not enough to merge an old account. Ask Supabase
            # Auth and require its explicit email-confirmation timestamp first.
            confirmed_auth_user = _auth_user_for_link(claims, access_token, confirmed_auth_user)
            confirmed_email = _normalized_email(confirmed_auth_user.email)
            if (
                not confirmed_auth_user.email_confirmed
                or confirmed_email != candidate_email
                or legacy_user.supabase_user_id is not None
            ):
                legacy_user = None
            else:
                candidate_email = confirmed_email

    if legacy_user is not None:
        user = legacy_user
        user.supabase_user_id = claims.supabase_user_id
        if user.profile is None:
            user.profile = _profile_for_claims(claims)
        else:
            if claims.display_name and not user.profile.display_name:
                user.profile.display_name = claims.display_name[:120]
            if claims.avatar_url and not user.profile.avatar_url:
                user.profile.avatar_url = claims.avatar_url[:500]
        try:
            record_audit_event(
                db,
                "auth.user_linked",
                user_id=user.id,
                resource_type="user",
                resource_id=str(user.id),
                metadata={"provider": "supabase", "action": "linked_confirmed_email"},
            )
            db.commit()
            db.refresh(user)
            return user
        except IntegrityError:
            db.rollback()
            user = db.scalar(select(User).where(User.supabase_user_id == claims.supabase_user_id))
            if user is None:
                raise

    # Avoid colliding with an old account (or a different linked account) when email
    # confirmation was absent. The new Auth identity still receives its own app row.
    email_owner = db.scalar(select(User).where(User.email == candidate_email)) if candidate_email else None
    email_for_new_user = candidate_email if email_owner is None else None
    user = User(
        supabase_user_id=claims.supabase_user_id,
        email=email_for_new_user,
        role=UserRole.citizen,
        is_active=True,
    )
    user.profile = _profile_for_claims(claims)
    db.add(user)
    try:
        db.flush()
        record_audit_event(
            db,
            "auth.user_synced",
            user_id=user.id,
            resource_type="user",
            resource_id=str(user.id),
            metadata={"provider": "supabase", "action": "created"},
        )
        db.commit()
        db.refresh(user)
        return user
    except IntegrityError:
        db.rollback()
        user = db.scalar(select(User).where(User.supabase_user_id == claims.supabase_user_id))
        if user is None:
            raise
        return user


def is_account_deletion_blocked(db: Session, supabase_user_id) -> bool:
    deletion_hash = supabase_user_id_hash(supabase_user_id)
    return db.scalar(
        select(AccountDeletionRequest.id).where(
            AccountDeletionRequest.supabase_user_id_hash == deletion_hash
        )
    ) is not None


def verify_request_claims(request: Request) -> tuple[VerifiedSupabaseClaims, str]:
    token = _extract_bearer_token(request)
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
    try:
        return verify_supabase_access_token(token), token
    except SupabaseAuthUnavailable as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Supabase Auth is unavailable") from exc
    except SupabaseAuthError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc


def current_user(
    verified: tuple[VerifiedSupabaseClaims, str] = Depends(verify_request_claims),
    db: Session = Depends(get_db),
) -> User:
    claims, access_token = verified
    if is_account_deletion_blocked(db, claims.supabase_user_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account deletion is in progress or this account has been deleted.",
        )
    try:
        user = sync_supabase_user(db, claims=claims, access_token=access_token)
    except SupabaseAuthUnavailable as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Supabase Auth is unavailable") from exc
    except SupabaseAuthError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is inactive")
    return user


def require_roles(*allowed_roles: UserRole) -> Callable[[User], User]:
    def _role_guard(user: User = Depends(current_user)) -> User:
        if user.role not in allowed_roles:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions")
        return user

    return _role_guard
