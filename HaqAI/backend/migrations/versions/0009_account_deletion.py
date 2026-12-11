"""Add a durable outbox for privacy account-deletion requests.

Revision ID: 0009_account_deletion
Revises: 0008_research_ingestion
"""

from alembic import op
import sqlalchemy as sa


revision = "0009_account_deletion"
down_revision = "0008_research_ingestion"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "account_deletion_requests",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("supabase_user_id", sa.Uuid(), nullable=True),
        sa.Column("supabase_user_id_hash", sa.String(length=64), nullable=False),
        sa.Column("status_token_hash", sa.String(length=64), nullable=False),
        sa.Column("internal_user_id", sa.Uuid(), nullable=True),
        sa.Column("storage_buckets", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("current_step", sa.String(length=32), nullable=True),
        sa.Column("storage_deleted", sa.Boolean(), nullable=False),
        sa.Column("auth_deleted", sa.Boolean(), nullable=False),
        sa.Column("database_deleted", sa.Boolean(), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("last_error_code", sa.String(length=80), nullable=True),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("requested_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("supabase_user_id"),
        sa.UniqueConstraint("supabase_user_id_hash"),
        sa.UniqueConstraint("status_token_hash"),
    )
    op.create_index(
        "ix_account_deletion_requests_status_updated",
        "account_deletion_requests",
        ["status", "updated_at"],
        unique=False,
    )

    connection = op.get_bind()
    if connection.dialect.name == "postgresql" and connection.scalar(
        sa.text("SELECT to_regprocedure('auth.uid()') IS NOT NULL")
    ):
        # The outbox contains raw account identifiers while work is pending. Only the
        # privileged backend role may access it; authenticated clients get no policy.
        connection.exec_driver_sql(
            "ALTER TABLE public.account_deletion_requests ENABLE ROW LEVEL SECURITY"
        )
        connection.exec_driver_sql(
            "REVOKE ALL ON public.account_deletion_requests FROM PUBLIC, anon, authenticated"
        )
        connection.exec_driver_sql(
            "GRANT ALL ON public.account_deletion_requests TO service_role"
        )


def downgrade() -> None:
    op.drop_index(
        "ix_account_deletion_requests_status_updated",
        table_name="account_deletion_requests",
    )
    op.drop_table("account_deletion_requests")
