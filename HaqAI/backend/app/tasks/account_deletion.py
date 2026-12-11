from datetime import datetime, timedelta, timezone
import logging
import uuid

from celery import shared_task
from sqlalchemy import delete, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.account_deletion_models import AccountDeletionRequest
from app.config import get_settings
from app.database import SessionLocal
from app.models import (
    AIUsageLog,
    AuditEvent,
    ChatConversation,
    ChatMessage,
    Document,
    DocumentAnalysis,
    DocumentExtraction,
    User,
    UserLocation,
    UserProfile,
)
from app.opportunity_models import SavedOpportunity
from app.profile_models import UserInterestCategory
from app.security import SupabaseAuthError
from app.services.account_deletion import (
    AccountDeletionServiceError,
    delete_supabase_auth_user,
)
from app.services.storage import StorageError, SupabaseStorageService

logger = logging.getLogger(__name__)

PROCESSING_LEASE = timedelta(minutes=10)
STORAGE_SETTLE_DELAY = timedelta(seconds=60)
MAX_TASK_RETRIES = 10


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _request_snapshot(request_id: uuid.UUID) -> dict | None:
    """Claim a pending request and copy the data needed outside the DB transaction."""
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        request = db.scalar(
            select(AccountDeletionRequest)
            .where(AccountDeletionRequest.id == request_id)
            .with_for_update()
        )
        if request is None or request.status in {"completed", "failed"}:
            return None
        if (
            request.status == "pending"
            and request.next_attempt_at is not None
            and _as_utc(request.next_attempt_at) > now
        ):
            return None
        if (
            request.status == "processing"
            and request.updated_at is not None
            and _as_utc(request.updated_at) > now - PROCESSING_LEASE
        ):
            return None

        request.status = "processing"
        request.current_step = request.current_step or "storage"
        request.attempts += 1
        request.last_error_code = None
        request.next_attempt_at = None
        request.updated_at = now
        db.commit()
        return {
            "id": request.id,
            "internal_user_id": request.internal_user_id,
            "supabase_user_id": request.supabase_user_id,
            "storage_buckets": list(request.storage_buckets or []),
            "storage_deleted": request.storage_deleted,
            "auth_deleted": request.auth_deleted,
            "database_deleted": request.database_deleted,
            "current_step": request.current_step,
            "next_attempt_at": request.next_attempt_at,
        }


def _mark_step(
    request_id: uuid.UUID,
    *,
    step: str,
    status: str = "processing",
    **values: object,
) -> None:
    with SessionLocal() as db:
        request = db.get(AccountDeletionRequest, request_id)
        if request is None:
            return
        for key, value in values.items():
            setattr(request, key, value)
        request.current_step = step
        request.status = status
        request.updated_at = datetime.now(timezone.utc)
        db.commit()


def _delete_owned_rows(db: Session, internal_user_id: uuid.UUID) -> None:
    """Delete citizen-owned rows in FK-safe order in the current DB transaction."""
    db.execute(delete(ChatMessage).where(ChatMessage.user_id == internal_user_id))
    db.execute(delete(AIUsageLog).where(AIUsageLog.user_id == internal_user_id))
    db.execute(delete(DocumentAnalysis).where(DocumentAnalysis.user_id == internal_user_id))
    db.execute(delete(DocumentExtraction).where(DocumentExtraction.user_id == internal_user_id))
    db.execute(delete(ChatConversation).where(ChatConversation.user_id == internal_user_id))
    db.execute(delete(Document).where(Document.user_id == internal_user_id))
    db.execute(delete(UserLocation).where(UserLocation.user_id == internal_user_id))
    db.execute(delete(UserProfile).where(UserProfile.user_id == internal_user_id))
    db.execute(delete(UserInterestCategory).where(UserInterestCategory.user_id == internal_user_id))
    db.execute(delete(SavedOpportunity).where(SavedOpportunity.user_id == internal_user_id))
    # Audit entries are owned account data and are removed; independent opportunity
    # verification/research records retain their ON DELETE SET NULL attribution.
    db.execute(delete(AuditEvent).where(AuditEvent.user_id == internal_user_id))
    db.execute(delete(User).where(User.id == internal_user_id))


def _process_account_deletion(request_id: uuid.UUID) -> dict[str, str]:
    snapshot = _request_snapshot(request_id)
    if snapshot is None:
        return {"status": "not_pending"}

    try:
        settings = get_settings()
        if not snapshot["auth_deleted"]:
            supabase_user_id = snapshot["supabase_user_id"]
            if supabase_user_id is not None:
                delete_supabase_auth_user(supabase_user_id, settings)
            settle_at = datetime.now(timezone.utc) + STORAGE_SETTLE_DELAY
            _mark_step(
                request_id,
                step="storage_wait",
                status="pending",
                auth_deleted=True,
                supabase_user_id=None,
                next_attempt_at=settle_at,
            )
            return {"status": "pending"}

        if not snapshot["storage_deleted"]:
            internal_user_id = snapshot["internal_user_id"]
            if internal_user_id is not None:
                storage = SupabaseStorageService(settings)
                prefix = f"users/{internal_user_id}/documents"
                for bucket in snapshot["storage_buckets"]:
                    storage.delete_prefix(prefix, bucket=bucket)
            _mark_step(request_id, step="database", storage_deleted=True)

        with SessionLocal() as db:
            request = db.scalar(
                select(AccountDeletionRequest)
                .where(AccountDeletionRequest.id == request_id)
                .with_for_update()
            )
            if request is None:
                return {"status": "not_found"}
            if not request.database_deleted:
                if request.internal_user_id is not None:
                    _delete_owned_rows(db, request.internal_user_id)
                request.database_deleted = True
            request.status = "completed"
            request.current_step = "completed"
            request.last_error_code = None
            request.next_attempt_at = None
            request.supabase_user_id = None
            request.internal_user_id = None
            request.storage_buckets = []
            request.completed_at = datetime.now(timezone.utc)
            request.updated_at = request.completed_at
            db.commit()
        return {"status": "completed"}
    except (AccountDeletionServiceError, StorageError, SupabaseAuthError, SQLAlchemyError):
        raise
    except Exception as exc:  # noqa: BLE001
        logger.warning("Account deletion failed with %s", type(exc).__name__)
        raise AccountDeletionServiceError("deletion_step_failed") from exc


def _record_failure(request_id: uuid.UUID, code: str, *, terminal: bool) -> None:
    with SessionLocal() as db:
        request = db.get(AccountDeletionRequest, request_id)
        if request is None or request.status == "completed":
            return
        request.status = "failed" if terminal else "pending"
        request.last_error_code = code[:80]
        now = datetime.now(timezone.utc)
        if terminal:
            retry_cycle = max(0, request.attempts // MAX_TASK_RETRIES - 1)
            retry_delay = min(3600, 60 * (2 ** min(retry_cycle, 6)))
            request.next_attempt_at = now + timedelta(seconds=retry_delay)
        else:
            request.next_attempt_at = None
        request.updated_at = now
        db.commit()


@shared_task(
    bind=True,
    name="app.tasks.account_deletion.process_account_deletion",
    max_retries=MAX_TASK_RETRIES,
)
def process_account_deletion(self, request_id: str) -> dict[str, str]:
    """Run the resumable Auth -> Storage -> DB deletion saga."""
    try:
        parsed_id = uuid.UUID(request_id)
        return _process_account_deletion(parsed_id)
    except (AccountDeletionServiceError, StorageError, SupabaseAuthError, SQLAlchemyError) as exc:
        parsed_id = uuid.UUID(request_id)
        retries = int(self.request.retries or 0)
        terminal = retries >= MAX_TASK_RETRIES
        code = getattr(exc, "code", "deletion_step_failed")
        _record_failure(parsed_id, code, terminal=terminal)
        if terminal:
            logger.error("Account deletion request reached retry limit (%s)", code)
            return {"status": "failed"}
        raise self.retry(exc=exc, countdown=min(300, 2 ** retries))


@shared_task(name="app.tasks.account_deletion.sweep_pending_account_deletions")
def sweep_pending_account_deletions() -> dict[str, int]:
    """Recover outbox rows if the API process or broker failed after persistence."""
    now = datetime.now(timezone.utc)
    cutoff = now - PROCESSING_LEASE
    with SessionLocal() as db:
        requests = db.scalars(
            select(AccountDeletionRequest)
            .where(
                (
                    (AccountDeletionRequest.status == "pending")
                    & (
                        AccountDeletionRequest.next_attempt_at.is_(None)
                        | (AccountDeletionRequest.next_attempt_at <= now)
                    )
                )
                | (
                    (AccountDeletionRequest.status == "processing")
                    & (AccountDeletionRequest.updated_at < cutoff)
                )
                | (
                    (AccountDeletionRequest.status == "failed")
                    & (AccountDeletionRequest.next_attempt_at <= now)
                )
            )
            .with_for_update(skip_locked=True)
        ).all()
        request_ids = []
        for request in requests:
            if request.status in {"processing", "failed"}:
                request.status = "pending"
                request.next_attempt_at = None
                request.updated_at = now
            request_ids.append(str(request.id))
        db.commit()
    for request_id in request_ids:
        process_account_deletion.delay(request_id)
    return {"enqueued": len(request_ids)}
