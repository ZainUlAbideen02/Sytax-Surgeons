"""Add verified public catalogue metadata and source refresh state.

Revision ID: 0012_opportunity_catalog
Revises: 0011_opportunity_details
"""

import re

from alembic import op
import sqlalchemy as sa


revision = "0012_opportunity_catalog"
down_revision = "0011_opportunity_details"
branch_labels = None
depends_on = None


def _slugify(title: str, row_id: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:180] or "opportunity"
    return f"{base}-{row_id.replace('-', '')[:12]}"


def upgrade() -> None:
    with op.batch_alter_table("opportunities") as batch:
        batch.add_column(sa.Column("slug", sa.String(length=220), nullable=True))
        batch.add_column(sa.Column("short_description", sa.String(length=600), nullable=True))
        batch.add_column(sa.Column("government_level", sa.String(length=20), nullable=False, server_default="federal"))
        batch.add_column(sa.Column("province", sa.String(length=80), nullable=True))
        batch.add_column(sa.Column("eligible_regions", sa.JSON(), nullable=False, server_default="[]"))
        batch.add_column(sa.Column("target_audience", sa.JSON(), nullable=False, server_default="[]"))
        batch.add_column(sa.Column("keywords", sa.JSON(), nullable=False, server_default="[]"))
        batch.add_column(sa.Column("funding_type", sa.String(length=20), nullable=False, server_default="other"))
        batch.add_column(sa.Column("amount_or_benefit", sa.Text(), nullable=True))
        batch.add_column(sa.Column("application_method", sa.String(length=40), nullable=False, server_default="unknown"))
        batch.add_column(sa.Column("application_steps", sa.JSON(), nullable=False, server_default="[]"))
        batch.add_column(sa.Column("information_url", sa.String(length=2048), nullable=True))
        batch.add_column(sa.Column("official_contact", sa.JSON(), nullable=True))
        batch.add_column(sa.Column("source_review_pending", sa.Boolean(), nullable=False, server_default=sa.false()))
        batch.drop_constraint("ck_opportunities_status", type_="check")
        batch.create_check_constraint(
            "ck_opportunities_status",
            "status IN ('active', 'closed', 'expired', 'unknown', 'upcoming', 'ongoing', 'paused')",
        )
        batch.create_check_constraint(
            "ck_opportunities_government_level",
            "government_level IN ('federal', 'provincial', 'district')",
        )
        batch.create_check_constraint(
            "ck_opportunities_funding_type",
            "funding_type IN ('grant', 'scholarship', 'loan', 'subsidy', 'training', 'service', 'other')",
        )

    bind = op.get_bind()
    opportunities = sa.table(
        "opportunities",
        sa.column("id", sa.Uuid()),
        sa.column("title", sa.String()),
        sa.column("description", sa.Text()),
        sa.column("slug", sa.String()),
        sa.column("short_description", sa.String()),
    )
    for row in bind.execute(sa.select(opportunities.c.id, opportunities.c.title, opportunities.c.description)):
        row_id = str(row.id)
        bind.execute(
            opportunities.update().where(opportunities.c.id == row.id).values(
                slug=_slugify(row.title or "opportunity", row_id),
                short_description=(row.description or "")[:600] or None,
            )
        )
    with op.batch_alter_table("opportunities") as batch:
        batch.alter_column("slug", existing_type=sa.String(length=220), nullable=False)
        batch.create_index("ix_opportunities_slug", ["slug"], unique=True)

    with op.batch_alter_table("opportunity_sources") as batch:
        batch.add_column(sa.Column("last_checked_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("last_successful_check_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("content_hash", sa.String(length=64), nullable=True))
        batch.add_column(sa.Column("last_check_error", sa.String(length=300), nullable=True))
        batch.add_column(sa.Column("change_detected_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("change_pending", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    with op.batch_alter_table("opportunity_sources") as batch:
        batch.drop_column("change_pending")
        batch.drop_column("change_detected_at")
        batch.drop_column("content_hash")
        batch.drop_column("last_check_error")
        batch.drop_column("last_successful_check_at")
        batch.drop_column("last_checked_at")
    with op.batch_alter_table("opportunities") as batch:
        batch.drop_index("ix_opportunities_slug")
        batch.drop_constraint("ck_opportunities_funding_type", type_="check")
        batch.drop_constraint("ck_opportunities_government_level", type_="check")
        batch.drop_constraint("ck_opportunities_status", type_="check")
        batch.create_check_constraint(
            "ck_opportunities_status",
            "status IN ('active', 'closed', 'expired', 'unknown')",
        )
        batch.drop_column("source_review_pending")
        batch.drop_column("official_contact")
        batch.drop_column("information_url")
        batch.drop_column("application_steps")
        batch.drop_column("application_method")
        batch.drop_column("amount_or_benefit")
        batch.drop_column("funding_type")
        batch.drop_column("keywords")
        batch.drop_column("target_audience")
        batch.drop_column("eligible_regions")
        batch.drop_column("province")
        batch.drop_column("government_level")
        batch.drop_column("short_description")
        batch.drop_column("slug")
