import uuid
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Table,
    Column,
    Text,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

UUIDType = Uuid(as_uuid=True)


opportunity_locations = Table(
    "opportunity_locations",
    Base.metadata,
    Column(
        "opportunity_id",
        UUIDType,
        ForeignKey("opportunities.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "location_id",
        UUIDType,
        ForeignKey("locations.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Index("ix_opportunity_locations_location", "location_id"),
)


class OpportunityCategory(Base):
    __tablename__ = "opportunity_categories"
    __table_args__ = (
        Index("ix_opportunity_categories_active_order", "is_active", "sort_order"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUIDType, primary_key=True, default=uuid.uuid4)
    slug: Mapped[str] = mapped_column(String(80), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(String(500), nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    opportunities: Mapped[list["Opportunity"]] = relationship(back_populates="category")


class Opportunity(Base):
    __tablename__ = "opportunities"
    __table_args__ = (
        CheckConstraint(
            "status IN ('active', 'closed', 'expired', 'unknown', 'upcoming', 'ongoing', 'paused')",
            name="ck_opportunities_status",
        ),
        CheckConstraint(
            "verification_status IN ('unverified', 'verified', 'needs_review', 'conflicting', 'rejected')",
            name="ck_opportunities_verification_status",
        ),
        CheckConstraint(
            "application_url IS NULL OR lower(application_url) LIKE 'https://%'",
            name="ck_opportunities_application_url_https",
        ),
        CheckConstraint(
            "government_level IN ('federal', 'provincial', 'district')",
            name="ck_opportunities_government_level",
        ),
        CheckConstraint(
            "funding_type IN ('grant', 'scholarship', 'loan', 'subsidy', 'training', 'service', 'other')",
            name="ck_opportunities_funding_type",
        ),
        Index("ix_opportunities_publication", "verification_status", "status", "updated_at"),
        Index("ix_opportunities_category_status", "category_id", "verification_status", "status"),
        Index("ix_opportunities_deadline", "deadline"),
        Index("ix_opportunities_title", "title"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUIDType, primary_key=True, default=uuid.uuid4)
    slug: Mapped[str] = mapped_column(
        String(220), nullable=False, unique=True,
        default=lambda: f"opportunity-{uuid.uuid4().hex}",
    )
    category_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("opportunity_categories.id", ondelete="RESTRICT"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(250), nullable=False)
    organization: Mapped[str | None] = mapped_column(String(250), nullable=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    short_description: Mapped[str | None] = mapped_column(String(600), nullable=True)
    government_level: Mapped[str] = mapped_column(String(20), nullable=False, default="federal")
    province: Mapped[str | None] = mapped_column(String(80), nullable=True)
    eligible_regions: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    target_audience: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    keywords: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    funding_type: Mapped[str] = mapped_column(String(20), nullable=False, default="other")
    amount_or_benefit: Mapped[str | None] = mapped_column(Text, nullable=True)
    benefits: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    eligibility: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    required_documents: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    application_procedure: Mapped[str | None] = mapped_column(Text, nullable=True)
    application_method: Mapped[str] = mapped_column(String(40), nullable=False, default="unknown")
    application_steps: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    application_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    information_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    official_contact: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    publication_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    opening_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    deadline: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="unknown")
    verification_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="unverified", index=True
    )
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    source_review_pending: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    verified_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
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

    category: Mapped[OpportunityCategory] = relationship(back_populates="opportunities")
    locations: Mapped[list["Location"]] = relationship(
        "Location", secondary=opportunity_locations
    )
    sources: Mapped[list["OpportunitySource"]] = relationship(
        back_populates="opportunity",
        cascade="all, delete-orphan",
        order_by="OpportunitySource.created_at",
    )
    verifications: Mapped[list["OpportunityVerification"]] = relationship(
        back_populates="opportunity",
        cascade="all, delete-orphan",
        order_by="OpportunityVerification.verified_at.desc()",
    )


class OpportunitySource(Base):
    __tablename__ = "opportunity_sources"
    __table_args__ = (
        CheckConstraint("lower(url) LIKE 'https://%'", name="ck_opportunity_sources_https_url"),
        CheckConstraint(
            "source_type IN ('official', 'institution', 'secondary')",
            name="ck_opportunity_sources_source_type",
        ),
        CheckConstraint(
            "is_official = false OR source_type = 'official'",
            name="ck_opportunity_sources_official_label",
        ),
        Index("ix_opportunity_sources_opportunity", "opportunity_id"),
        Index("ix_opportunity_sources_domain", "domain"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUIDType, primary_key=True, default=uuid.uuid4)
    opportunity_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("opportunities.id", ondelete="CASCADE"), nullable=False
    )
    url: Mapped[str] = mapped_column(String(2048), nullable=False)
    domain: Mapped[str] = mapped_column(String(255), nullable=False)
    title: Mapped[str | None] = mapped_column(String(300), nullable=True)
    source_type: Mapped[str] = mapped_column(String(40), nullable=False, default="secondary")
    is_official: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    retrieved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_successful_check_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    content_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    last_check_error: Mapped[str | None] = mapped_column(String(300), nullable=True)
    change_detected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    change_pending: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    added_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    opportunity: Mapped[Opportunity] = relationship(back_populates="sources")


class OpportunityVerification(Base):
    __tablename__ = "opportunity_verifications"
    __table_args__ = (
        CheckConstraint(
            "verification_status IN ('verified', 'needs_review', 'conflicting', 'rejected')",
            name="ck_opportunity_verifications_status",
        ),
        Index("ix_opportunity_verifications_opp_time", "opportunity_id", "verified_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUIDType, primary_key=True, default=uuid.uuid4)
    opportunity_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("opportunities.id", ondelete="CASCADE"), nullable=False
    )
    verified_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    verification_status: Mapped[str] = mapped_column(String(20), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    verified_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    source_snapshot: Mapped[list[dict]] = mapped_column(JSON, nullable=False, default=list)

    opportunity: Mapped[Opportunity] = relationship(back_populates="verifications")


class SavedOpportunity(Base):
    __tablename__ = "saved_opportunities"
    __table_args__ = (Index("ix_saved_opportunities_opportunity", "opportunity_id"),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    opportunity_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("opportunities.id", ondelete="CASCADE"), primary_key=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ResearchCandidate(Base):
    __tablename__ = "research_candidates"
    __table_args__ = (
        CheckConstraint("lower(url) LIKE 'https://%'", name="ck_research_candidates_https_url"),
        CheckConstraint("score >= 0 AND score <= 1", name="ck_research_candidates_score"),
        CheckConstraint(
            "review_status IN ('candidate', 'conflicting')",
            name="ck_research_candidates_review_status",
        ),
        Index("ix_research_candidates_query_time", "query_key", "retrieved_at"),
        Index("ix_research_candidates_review_time", "review_status", "retrieved_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUIDType, primary_key=True, default=uuid.uuid4)
    requested_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    source_registry_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("research_sources.id", ondelete="SET NULL"), nullable=True
    )
    ingestion_log_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("research_ingestion_logs.id", ondelete="SET NULL"), nullable=True
    )
    query: Mapped[str] = mapped_column(String(300), nullable=False)
    query_key: Mapped[str] = mapped_column(String(300), nullable=False)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    url: Mapped[str] = mapped_column(String(2048), nullable=False)
    domain: Mapped[str] = mapped_column(String(255), nullable=False)
    content: Mapped[str | None] = mapped_column(Text, nullable=True)
    score: Mapped[float] = mapped_column(Float, nullable=False)
    source_classification: Mapped[str] = mapped_column(String(64), nullable=False)
    official_domain_candidate: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    review_status: Mapped[str] = mapped_column(String(20), nullable=False, default="candidate")
    conflict_group_key: Mapped[str | None] = mapped_column(String(300), nullable=True)
    potential_conflicts: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
