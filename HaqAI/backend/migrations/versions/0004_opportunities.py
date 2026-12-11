"""Verified opportunities, sources, saved items, and research candidates.

Revision ID: 0004_opportunities
Revises: 0003_supabase_auth
"""

from datetime import datetime, timezone
import uuid

from alembic import op
import sqlalchemy as sa


revision = "0004_opportunities"
down_revision = "0003_supabase_auth"
branch_labels = None
depends_on = None


def _category_rows():
    labels = [
        ("scholarships-education", "Scholarships and education"),
        ("financial-assistance", "Financial assistance"),
        ("government-subsidies", "Government subsidies"),
        ("healthcare", "Healthcare"),
        ("agriculture", "Agriculture"),
        ("business-support", "Business support"),
        ("jobs-employment", "Jobs and employment"),
        ("skills-training", "Skills and training"),
        ("youth-development", "Youth development"),
        ("social-welfare", "Social welfare"),
    ]
    return [
        {
            "id": uuid.uuid5(uuid.NAMESPACE_URL, f"https://dastak.pk/categories/{slug}"),
            "slug": slug,
            "name": name,
            "description": None,
            "sort_order": order,
            "is_active": True,
            "created_at": datetime.now(timezone.utc),
        }
        for order, (slug, name) in enumerate(labels, start=1)
    ]


def upgrade() -> None:
    uuid_type = sa.Uuid(as_uuid=True)
    op.create_table(
        "opportunity_categories",
        sa.Column("id", uuid_type, primary_key=True, nullable=False),
        sa.Column("slug", sa.String(length=80), nullable=False, unique=True),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index(
        "ix_opportunity_categories_active_order",
        "opportunity_categories",
        ["is_active", "sort_order"],
    )

    op.create_table(
        "opportunities",
        sa.Column("id", uuid_type, primary_key=True, nullable=False),
        sa.Column(
            "category_id",
            uuid_type,
            sa.ForeignKey("opportunity_categories.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("title", sa.String(length=250), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("benefits", sa.JSON(), nullable=False),
        sa.Column("eligibility", sa.JSON(), nullable=False),
        sa.Column("required_documents", sa.JSON(), nullable=False),
        sa.Column("application_procedure", sa.Text(), nullable=True),
        sa.Column("deadline", sa.Date(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="unknown"),
        sa.Column("verification_status", sa.String(length=20), nullable=False, server_default="unverified"),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("verified_by", uuid_type, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_by", uuid_type, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("updated_by", uuid_type, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "status IN ('active', 'closed', 'expired', 'unknown')",
            name="ck_opportunities_status",
        ),
        sa.CheckConstraint(
            "verification_status IN ('unverified', 'verified', 'needs_review', 'conflicting', 'rejected')",
            name="ck_opportunities_verification_status",
        ),
    )
    op.create_index(
        "ix_opportunities_publication",
        "opportunities",
        ["verification_status", "status", "updated_at"],
    )
    op.create_index(
        "ix_opportunities_category_status",
        "opportunities",
        ["category_id", "verification_status", "status"],
    )
    op.create_index("ix_opportunities_deadline", "opportunities", ["deadline"])
    op.create_index("ix_opportunities_title", "opportunities", ["title"])
    op.create_index("ix_opportunities_verification_status", "opportunities", ["verification_status"])

    op.create_table(
        "opportunity_locations",
        sa.Column(
            "opportunity_id",
            uuid_type,
            sa.ForeignKey("opportunities.id", ondelete="CASCADE"),
            primary_key=True,
            nullable=False,
        ),
        sa.Column(
            "location_id",
            uuid_type,
            sa.ForeignKey("locations.id", ondelete="CASCADE"),
            primary_key=True,
            nullable=False,
        ),
    )
    op.create_index(
        "ix_opportunity_locations_location",
        "opportunity_locations",
        ["location_id"],
    )

    op.create_table(
        "opportunity_sources",
        sa.Column("id", uuid_type, primary_key=True, nullable=False),
        sa.Column(
            "opportunity_id",
            uuid_type,
            sa.ForeignKey("opportunities.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("url", sa.String(length=2048), nullable=False),
        sa.Column("domain", sa.String(length=255), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=True),
        sa.Column("source_type", sa.String(length=40), nullable=False, server_default="secondary"),
        sa.Column("is_official", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("added_by", uuid_type, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("lower(url) LIKE 'https://%'", name="ck_opportunity_sources_https_url"),
        sa.CheckConstraint(
            "source_type IN ('official', 'institution', 'secondary')",
            name="ck_opportunity_sources_source_type",
        ),
        sa.CheckConstraint(
            "is_official = false OR source_type = 'official'",
            name="ck_opportunity_sources_official_label",
        ),
    )
    op.create_index("ix_opportunity_sources_opportunity", "opportunity_sources", ["opportunity_id"])
    op.create_index("ix_opportunity_sources_domain", "opportunity_sources", ["domain"])

    op.create_table(
        "opportunity_verifications",
        sa.Column("id", uuid_type, primary_key=True, nullable=False),
        sa.Column(
            "opportunity_id",
            uuid_type,
            sa.ForeignKey("opportunities.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("verified_by", uuid_type, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("verification_status", sa.String(length=20), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("source_snapshot", sa.JSON(), nullable=False),
        sa.CheckConstraint(
            "verification_status IN ('verified', 'needs_review', 'conflicting', 'rejected')",
            name="ck_opportunity_verifications_status",
        ),
    )
    op.create_index(
        "ix_opportunity_verifications_opp_time",
        "opportunity_verifications",
        ["opportunity_id", "verified_at"],
    )

    op.create_table(
        "saved_opportunities",
        sa.Column(
            "user_id",
            uuid_type,
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            primary_key=True,
            nullable=False,
        ),
        sa.Column(
            "opportunity_id",
            uuid_type,
            sa.ForeignKey("opportunities.id", ondelete="CASCADE"),
            primary_key=True,
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index(
        "ix_saved_opportunities_opportunity",
        "saved_opportunities",
        ["opportunity_id"],
    )

    op.create_table(
        "research_candidates",
        sa.Column("id", uuid_type, primary_key=True, nullable=False),
        sa.Column("requested_by", uuid_type, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("query", sa.String(length=300), nullable=False),
        sa.Column("query_key", sa.String(length=300), nullable=False),
        sa.Column("title", sa.String(length=500), nullable=False),
        sa.Column("url", sa.String(length=2048), nullable=False),
        sa.Column("domain", sa.String(length=255), nullable=False),
        sa.Column("content", sa.Text(), nullable=True),
        sa.Column("score", sa.Float(), nullable=False),
        sa.Column("source_classification", sa.String(length=64), nullable=False),
        sa.Column("official_domain_candidate", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("review_status", sa.String(length=20), nullable=False, server_default="candidate"),
        sa.Column("conflict_group_key", sa.String(length=300), nullable=True),
        sa.Column("potential_conflicts", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("lower(url) LIKE 'https://%'", name="ck_research_candidates_https_url"),
        sa.CheckConstraint("score >= 0 AND score <= 1", name="ck_research_candidates_score"),
        sa.CheckConstraint(
            "review_status IN ('candidate', 'conflicting')",
            name="ck_research_candidates_review_status",
        ),
    )
    op.create_index(
        "ix_research_candidates_query_time",
        "research_candidates",
        ["query_key", "retrieved_at"],
    )
    op.create_index(
        "ix_research_candidates_review_time",
        "research_candidates",
        ["review_status", "retrieved_at"],
    )

    categories = sa.table(
        "opportunity_categories",
        sa.column("id", uuid_type),
        sa.column("slug", sa.String()),
        sa.column("name", sa.String()),
        sa.column("description", sa.String()),
        sa.column("sort_order", sa.Integer()),
        sa.column("is_active", sa.Boolean()),
        sa.column("created_at", sa.DateTime(timezone=True)),
    )
    op.bulk_insert(categories, _category_rows())


def downgrade() -> None:
    op.drop_index("ix_research_candidates_review_time", table_name="research_candidates")
    op.drop_index("ix_research_candidates_query_time", table_name="research_candidates")
    op.drop_table("research_candidates")
    op.drop_index("ix_saved_opportunities_opportunity", table_name="saved_opportunities")
    op.drop_table("saved_opportunities")
    op.drop_index("ix_opportunity_verifications_opp_time", table_name="opportunity_verifications")
    op.drop_table("opportunity_verifications")
    op.drop_index("ix_opportunity_sources_domain", table_name="opportunity_sources")
    op.drop_index("ix_opportunity_sources_opportunity", table_name="opportunity_sources")
    op.drop_table("opportunity_sources")
    op.drop_index("ix_opportunity_locations_location", table_name="opportunity_locations")
    op.drop_table("opportunity_locations")
    op.drop_index("ix_opportunities_verification_status", table_name="opportunities")
    op.drop_index("ix_opportunities_title", table_name="opportunities")
    op.drop_index("ix_opportunities_deadline", table_name="opportunities")
    op.drop_index("ix_opportunities_category_status", table_name="opportunities")
    op.drop_index("ix_opportunities_publication", table_name="opportunities")
    op.drop_table("opportunities")
    op.drop_index("ix_opportunity_categories_active_order", table_name="opportunity_categories")
    op.drop_table("opportunity_categories")
