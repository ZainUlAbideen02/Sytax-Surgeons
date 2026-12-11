"""Add locality and normalized category interests to citizen profiles.

Revision ID: 0010_profile_preferences
Revises: 0009_account_deletion
"""

from alembic import op
import sqlalchemy as sa


revision = "0010_profile_preferences"
down_revision = "0009_account_deletion"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("user_profiles", sa.Column("city_locality", sa.String(length=120), nullable=True))
    op.create_table(
        "user_interest_categories",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("category_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["category_id"], ["opportunity_categories.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id", "category_id"),
    )
    op.create_index(
        "ix_user_interest_categories_category_id",
        "user_interest_categories",
        ["category_id"],
        unique=False,
    )

    connection = op.get_bind()
    if connection.dialect.name == "postgresql" and connection.scalar(
        sa.text("SELECT to_regprocedure('auth.uid()') IS NOT NULL")
    ):
        connection.exec_driver_sql(
            "ALTER TABLE public.user_interest_categories ENABLE ROW LEVEL SECURITY"
        )
        connection.exec_driver_sql(
            "REVOKE ALL ON public.user_interest_categories FROM PUBLIC, anon"
        )
        connection.exec_driver_sql(
            "GRANT SELECT, INSERT, UPDATE, DELETE ON public.user_interest_categories TO authenticated"
        )
        connection.exec_driver_sql(
            "GRANT ALL ON public.user_interest_categories TO service_role"
        )
        connection.exec_driver_sql(
            "CREATE POLICY dastak_0010_user_interest_categories_owner "
            "ON public.user_interest_categories FOR ALL TO authenticated "
            "USING (user_id = public.dastak_0005_current_user_id()) "
            "WITH CHECK (user_id = public.dastak_0005_current_user_id())"
        )


def downgrade() -> None:
    connection = op.get_bind()
    if connection.dialect.name == "postgresql" and connection.scalar(
        sa.text("SELECT to_regprocedure('auth.uid()') IS NOT NULL")
    ):
        # Keep RLS enabled during rollback so removing this policy cannot expose rows.
        connection.exec_driver_sql(
            "DROP POLICY IF EXISTS dastak_0010_user_interest_categories_owner "
            "ON public.user_interest_categories"
        )
    op.drop_index("ix_user_interest_categories_category_id", table_name="user_interest_categories")
    op.drop_table("user_interest_categories")
    op.drop_column("user_profiles", "city_locality")
