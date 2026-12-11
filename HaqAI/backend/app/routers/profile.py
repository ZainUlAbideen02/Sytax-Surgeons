import hmac
import logging
import secrets
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.account_deletion_models import AccountDeletionRequest
from app.config import get_settings
from app.database import get_db
from app.dependencies import current_user, sync_supabase_user, verify_request_claims
from app.models import Document, Location, User, UserLocation, UserProfile
from app.opportunity_models import OpportunityCategory
from app.profile_models import UserInterestCategory
from app.routers.auth import user_view
from app.schemas import AccountDeletionAccepted, AccountDeletionStatus, LocationUpdate, ProfileUpdate, UserRead
from app.security import SupabaseAuthError, SupabaseAuthUnavailable
from app.services.account_deletion import (
    AccountDeletionServiceError,
    deletion_status_token_hash,
    ensure_account_deletion_configured,
    supabase_user_id_hash,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/profile", tags=["profile"])


def _deletion_status(request: AccountDeletionRequest) -> AccountDeletionStatus:
    return AccountDeletionStatus(
        request_id=request.id,
        status=request.status,
        requested_at=request.requested_at,
        completed_at=request.completed_at,
        error_code=request.last_error_code,
    )


def _enqueue_account_deletion(request_id) -> None:
    # The durable outbox row is already committed. Beat also sweeps pending rows,
    # so a transient broker error does not lose the request.
    try:
        from app.tasks.account_deletion import process_account_deletion

        process_account_deletion.delay(str(request_id))
    except Exception as exc:  # noqa: BLE001
        logger.warning("Account deletion dispatch failed with %s", type(exc).__name__)


@router.get("", response_model=UserRead)
def profile(user: User = Depends(current_user)) -> UserRead:
    return user_view(user)


@router.delete("/account", response_model=AccountDeletionAccepted, status_code=status.HTTP_202_ACCEPTED)
def request_account_deletion(
    verified=Depends(verify_request_claims),
    db: Session = Depends(get_db),
) -> AccountDeletionAccepted:
    claims, access_token = verified
    try:
        ensure_account_deletion_configured(get_settings())
    except AccountDeletionServiceError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Account deletion is temporarily unavailable.",
        ) from exc

    identity_hash = supabase_user_id_hash(claims.supabase_user_id)
    deletion = db.scalar(
        select(AccountDeletionRequest).where(
            AccountDeletionRequest.supabase_user_id_hash == identity_hash
        )
    )
    status_token: str | None = None
    if deletion is None:
        try:
            user = sync_supabase_user(db, claims=claims, access_token=access_token)
        except SupabaseAuthUnavailable as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Supabase Auth is unavailable.",
            ) from exc
        except SupabaseAuthError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Unable to verify the current account.",
            ) from exc

        buckets = set(
            db.scalars(select(Document.storage_bucket).where(Document.user_id == user.id)).all()
        )
        default_bucket = get_settings().supabase_storage_bucket.strip()
        if default_bucket:
            buckets.add(default_bucket)
        request_id = uuid.uuid4()
        status_secret = secrets.token_urlsafe(32)
        status_token = f"{request_id}.{status_secret}"
        deletion = AccountDeletionRequest(
            id=request_id,
            supabase_user_id=claims.supabase_user_id,
            supabase_user_id_hash=identity_hash,
            status_token_hash=deletion_status_token_hash(status_secret),
            internal_user_id=user.id,
            storage_buckets=sorted(buckets),
            status="pending",
            current_step="storage",
        )
        user.is_active = False
        db.add(deletion)
        try:
            db.commit()
            db.refresh(deletion)
        except IntegrityError:
            db.rollback()
            status_token = None
            deletion = db.scalar(
                select(AccountDeletionRequest).where(
                    AccountDeletionRequest.supabase_user_id_hash == identity_hash
                )
            )
            if deletion is None:
                raise
    elif deletion.status == "failed":
        deletion.status = "pending"
        deletion.last_error_code = None
        deletion.next_attempt_at = None
        db.commit()
        db.refresh(deletion)

    _enqueue_account_deletion(deletion.id)
    return AccountDeletionAccepted(
        **_deletion_status(deletion).model_dump(),
        status_token=status_token,
    )


@router.get("/account/deletion", response_model=AccountDeletionStatus)
def account_deletion_status(
    request: Request,
    db: Session = Depends(get_db),
) -> AccountDeletionStatus:
    token = request.headers.get("X-Account-Deletion-Token", "")
    request_id_text, separator, status_secret = token.partition(".")
    if not separator or not status_secret:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Deletion status token required.")
    try:
        request_id = uuid.UUID(request_id_text)
        provided_hash = deletion_status_token_hash(status_secret)
    except (ValueError, UnicodeEncodeError) as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid deletion status token.") from exc
    deletion = db.get(AccountDeletionRequest, request_id)
    if deletion is None or not hmac.compare_digest(deletion.status_token_hash, provided_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid deletion status token.")
    if deletion.status == "pending":
        _enqueue_account_deletion(deletion.id)
    return _deletion_status(deletion)


@router.put("", response_model=UserRead)
def update_profile(
    payload: ProfileUpdate,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> UserRead:
    if user.profile is None:
        user.profile = UserProfile(user_id=user.id)
    if payload.display_name is not None:
        user.profile.display_name = payload.display_name.strip() or None
    if "city_locality" in payload.model_fields_set:
        city_locality = payload.city_locality
        user.profile.city_locality = city_locality.strip() or None if city_locality is not None else None
    if payload.preferred_language is not None:
        user.profile.preferred_language = payload.preferred_language.value
    if payload.interest_category_ids is not None:
        category_ids = set(payload.interest_category_ids)
        if category_ids:
            active_ids = set(
                db.scalars(
                    select(OpportunityCategory.id).where(
                        OpportunityCategory.id.in_(category_ids),
                        OpportunityCategory.is_active.is_(True),
                    )
                ).all()
            )
            if active_ids != category_ids:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="One or more selected categories are unavailable.",
                )
        db.execute(
            delete(UserInterestCategory).where(UserInterestCategory.user_id == user.id)
        )
        db.add_all(
            UserInterestCategory(user_id=user.id, category_id=category_id)
            for category_id in sorted(category_ids, key=str)
        )
        db.expire(user, ["interest_categories"])
    db.commit()
    db.refresh(user)
    return user_view(user)


@router.put("/location", response_model=UserRead)
def update_location(
    payload: LocationUpdate,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> UserRead:
    if not db.get(Location, payload.location_id):
        raise HTTPException(status_code=404, detail="Location not found")
    preference = db.query(UserLocation).filter_by(user_id=user.id).first()
    if preference:
        preference.location_id = payload.location_id
    else:
        db.add(UserLocation(user_id=user.id, location_id=payload.location_id, location_type="home"))
    db.commit()
    db.refresh(user)
    return user_view(user)
