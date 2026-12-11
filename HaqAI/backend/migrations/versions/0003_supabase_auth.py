"""Replace active Clerk identity with Supabase Auth identity.

Revision ID: 0003_supabase_auth
Revises: 0002_phase2_clerk_documents_ai
"""

from alembic import op
import sqlalchemy as sa


revision = "0003_supabase_auth"
down_revision = "0002_phase2_clerk_documents_ai"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("users") as batch_op:
        batch_op.add_column(sa.Column("supabase_user_id", sa.Uuid(as_uuid=True), nullable=True))
        batch_op.create_index("ix_users_supabase_user_id", ["supabase_user_id"], unique=True)
        batch_op.drop_index("ix_users_clerk_user_id")
        batch_op.drop_column("clerk_user_id")


def downgrade() -> None:
    # Provider IDs are not interchangeable; downgrade restores the old column empty.
    with op.batch_alter_table("users") as batch_op:
        batch_op.add_column(sa.Column("clerk_user_id", sa.String(length=255), nullable=True))
        batch_op.create_index("ix_users_clerk_user_id", ["clerk_user_id"], unique=True)
        batch_op.drop_index("ix_users_supabase_user_id")
        batch_op.drop_column("supabase_user_id")
