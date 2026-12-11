"""Add missing factual fields for reviewed public opportunities.

Revision ID: 0011_opportunity_details
Revises: 0010_profile_preferences
"""

from alembic import op
import sqlalchemy as sa


revision = "0011_opportunity_details"
down_revision = "0010_profile_preferences"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # All fields are nullable so existing reviewed opportunities remain intact.
    with op.batch_alter_table("opportunities") as batch_op:
        batch_op.add_column(sa.Column("organization", sa.String(length=250), nullable=True))
        batch_op.add_column(sa.Column("application_url", sa.String(length=2048), nullable=True))
        batch_op.add_column(sa.Column("publication_date", sa.Date(), nullable=True))
        batch_op.add_column(sa.Column("opening_date", sa.Date(), nullable=True))
        batch_op.create_check_constraint(
            "ck_opportunities_application_url_https",
            "application_url IS NULL OR lower(application_url) LIKE 'https://%'",
        )


def downgrade() -> None:
    with op.batch_alter_table("opportunities") as batch_op:
        batch_op.drop_constraint("ck_opportunities_application_url_https", type_="check")
        batch_op.drop_column("opening_date")
        batch_op.drop_column("publication_date")
        batch_op.drop_column("application_url")
        batch_op.drop_column("organization")
