import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Index, Integer, JSON, String, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class AccountDeletionRequest(Base):
    """Durable outbox state for a cross-service account deletion saga."""

    __tablename__ = "account_deletion_requests"
    __table_args__ = (
        Index("ix_account_deletion_requests_status_updated", "status", "updated_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    # Retain this hash after completion so old, locally verifiable JWTs cannot recreate
    # the deleted app account. The raw Supabase UUID is cleared after successful cleanup.
    supabase_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True, unique=True)
    supabase_user_id_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    status_token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    # Deliberately has no FK: the outbox must survive deletion of the users row.
    internal_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    storage_buckets: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    current_step: Mapped[str | None] = mapped_column(String(32), nullable=True)
    storage_deleted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    auth_deleted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    database_deleted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
