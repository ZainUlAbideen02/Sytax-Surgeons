import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base

UUIDType = Uuid(as_uuid=True)


class ResearchSourceRegistry(Base):
    __tablename__ = "research_sources"
    __table_args__ = (
        CheckConstraint(
            "interval_minutes >= 60 AND interval_minutes <= 10080",
            name="ck_research_sources_interval",
        ),
        CheckConstraint(
            "max_results >= 1 AND max_results <= 10",
            name="ck_research_sources_max_results",
        ),
        CheckConstraint("lower(base_url) LIKE 'https://%'", name="ck_research_sources_https_url"),
        Index("ix_research_sources_due", "enabled", "next_run_at"),
        Index("ix_research_sources_category", "category_id"),
        Index("ix_research_sources_location", "location_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUIDType, primary_key=True, default=uuid.uuid4)
    slug: Mapped[str] = mapped_column(String(80), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    base_url: Mapped[str] = mapped_column(String(2048), nullable=False)
    domain: Mapped[str] = mapped_column(String(255), nullable=False)
    query: Mapped[str] = mapped_column(String(300), nullable=False)
    category_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("opportunity_categories.id", ondelete="SET NULL"), nullable=True
    )
    location_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("locations.id", ondelete="SET NULL"), nullable=True
    )
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    interval_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=1440)
    max_results: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    next_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class ResearchIngestionLog(Base):
    __tablename__ = "research_ingestion_logs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued', 'running', 'succeeded', 'failed')",
            name="ck_research_ingestion_logs_status",
        ),
        CheckConstraint(
            "trigger_type IN ('manual', 'scheduled')",
            name="ck_research_ingestion_logs_trigger",
        ),
        CheckConstraint(
            "max_results >= 1 AND max_results <= 10",
            name="ck_research_ingestion_logs_max_results",
        ),
        CheckConstraint(
            "attempt_count >= 0 AND attempt_count <= 4",
            name="ck_research_ingestion_logs_attempt_count",
        ),
        Index("ix_research_ingestion_logs_source_created", "source_id", "created_at"),
        Index("ix_research_ingestion_logs_status_created", "status", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUIDType, primary_key=True, default=uuid.uuid4)
    source_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("research_sources.id", ondelete="SET NULL"), nullable=True
    )
    requested_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    task_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    query_snapshot: Mapped[str] = mapped_column(String(300), nullable=False)
    domain_snapshot: Mapped[str] = mapped_column(String(255), nullable=False)
    max_results: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    trigger_type: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="queued")
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    scheduled_for: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    results_found: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    candidates_created: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duplicates_skipped: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    out_of_scope_skipped: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ResearchCandidateUrlKey(Base):
    __tablename__ = "research_candidate_url_keys"

    normalized_url: Mapped[str] = mapped_column(String(2048), primary_key=True)
    candidate_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("research_candidates.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
