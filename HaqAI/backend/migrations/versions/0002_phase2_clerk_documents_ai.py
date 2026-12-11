"""Phase 2: Clerk identity migration, document storage, OCR extractions, AI analyses, chat, and audit tables."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0002_phase2_clerk_documents_ai"
down_revision = "0001_phase1_foundation"
branch_labels = None
depends_on = None


def _uuid_type():
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        return postgresql.UUID(as_uuid=True)
    return sa.String(36)


def upgrade() -> None:
    uuid_type = _uuid_type()
    bind = op.get_bind()

    # 1. Migrate users table from local password auth to Clerk identity while preserving existing rows.
    with op.batch_alter_table("users") as batch_op:
        batch_op.add_column(sa.Column("clerk_user_id", sa.String(255), nullable=True))
        batch_op.alter_column("email", existing_type=sa.String(320), nullable=True)
        batch_op.drop_column("password_hash")
        batch_op.create_index("ix_users_clerk_user_id", ["clerk_user_id"], unique=True)

    # 2. Extend user_profiles safely
    with op.batch_alter_table("user_profiles") as batch_op:
        batch_op.add_column(sa.Column("avatar_url", sa.String(500), nullable=True))

    # 3. Uploaded citizen documents metadata (binary files live in private Supabase Storage, never PostgreSQL)
    op.create_table(
        "documents",
        sa.Column("id", uuid_type, primary_key=True),
        sa.Column("user_id", uuid_type, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("original_filename", sa.String(255), nullable=False),
        sa.Column("storage_bucket", sa.String(100), nullable=False),
        sa.Column("storage_path", sa.String(512), nullable=False),
        sa.Column("mime_type", sa.String(100), nullable=False),
        sa.Column("file_size", sa.Integer(), nullable=False),
        sa.Column("sha256_checksum", sa.String(64), nullable=True),
        sa.Column("processing_status", sa.String(32), nullable=False, server_default="uploaded"),
        sa.Column("detected_language", sa.String(32), nullable=True),
        sa.Column("extracted_text", sa.Text(), nullable=True),
        sa.Column("ocr_engine", sa.String(64), nullable=True),
        sa.Column("ocr_confidence", sa.Float(), nullable=True),
        sa.Column("ocr_metadata", sa.JSON(), nullable=True),
        sa.Column("error_message", sa.String(500), nullable=True),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_documents_user_id", "documents", ["user_id"])
    op.create_index("ix_documents_user_created", "documents", ["user_id", "created_at"])
    op.create_index("ix_documents_storage_path", "documents", ["storage_path"], unique=True)

    # 4. Document extractions (tracks raw OCR output + user-reviewed edits)
    op.create_table(
        "document_extractions",
        sa.Column("id", uuid_type, primary_key=True),
        sa.Column("document_id", uuid_type, sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", uuid_type, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("raw_text", sa.Text(), nullable=True),
        sa.Column("reviewed_text", sa.Text(), nullable=True),
        sa.Column("is_user_edited", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("detected_language", sa.String(32), nullable=True),
        sa.Column("ocr_engine", sa.String(64), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("page_count", sa.Integer(), nullable=True),
        sa.Column("processing_status", sa.String(32), nullable=False, server_default="pending"),
        sa.Column("extraction_metadata", sa.JSON(), nullable=True),
        sa.Column("error_message", sa.String(500), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_document_extractions_document_id", "document_extractions", ["document_id"])
    op.create_index("ix_document_extractions_user_id", "document_extractions", ["user_id"])
    op.create_index("ix_document_extractions_doc_created", "document_extractions", ["document_id", "created_at"])

    # 5. Chat conversations
    op.create_table(
        "chat_conversations",
        sa.Column("id", uuid_type, primary_key=True),
        sa.Column("user_id", uuid_type, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(200), nullable=False, server_default="New Ask Dastak inquiry"),
        sa.Column("preferred_language", sa.String(10), nullable=False, server_default="ur"),
        sa.Column("document_id", uuid_type, sa.ForeignKey("documents.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_chat_conversations_user_id", "chat_conversations", ["user_id"])
    op.create_index("ix_chat_conversations_user_updated", "chat_conversations", ["user_id", "updated_at"])

    # 6. Structured document & inquiry analyses
    op.create_table(
        "document_analyses",
        sa.Column("id", uuid_type, primary_key=True),
        sa.Column("user_id", uuid_type, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("document_id", uuid_type, sa.ForeignKey("documents.id", ondelete="SET NULL"), nullable=True),
        sa.Column(
            "conversation_id",
            uuid_type,
            sa.ForeignKey("chat_conversations.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("input_source", sa.String(32), nullable=False, server_default="text"),
        sa.Column("input_preview", sa.String(300), nullable=True),
        sa.Column("response_language", sa.String(10), nullable=False, server_default="ur"),
        sa.Column("structured_response", sa.JSON(), nullable=True),
        sa.Column("model_name", sa.String(150), nullable=True),
        sa.Column("provider_name", sa.String(100), nullable=True),
        sa.Column("prompt_tokens", sa.Integer(), nullable=True),
        sa.Column("completion_tokens", sa.Integer(), nullable=True),
        sa.Column("total_tokens", sa.Integer(), nullable=True),
        sa.Column("estimated_cost_usd", sa.Float(), nullable=True),
        sa.Column("processing_status", sa.String(32), nullable=False, server_default="pending"),
        sa.Column("error_message", sa.String(500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_document_analyses_user_id", "document_analyses", ["user_id"])
    op.create_index("ix_document_analyses_document_id", "document_analyses", ["document_id"])
    op.create_index("ix_document_analyses_conversation_id", "document_analyses", ["conversation_id"])
    op.create_index("ix_document_analyses_user_created", "document_analyses", ["user_id", "created_at"])

    # 7. Chat messages
    op.create_table(
        "chat_messages",
        sa.Column("id", uuid_type, primary_key=True),
        sa.Column(
            "conversation_id",
            uuid_type,
            sa.ForeignKey("chat_conversations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("user_id", uuid_type, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("document_id", uuid_type, sa.ForeignKey("documents.id", ondelete="SET NULL"), nullable=True),
        sa.Column("analysis_id", uuid_type, sa.ForeignKey("document_analyses.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_chat_messages_conversation_id", "chat_messages", ["conversation_id"])
    op.create_index("ix_chat_messages_user_id", "chat_messages", ["user_id"])
    op.create_index("ix_chat_messages_conv_created", "chat_messages", ["conversation_id", "created_at"])

    # 8. AI usage & cost logs
    op.create_table(
        "ai_usage_logs",
        sa.Column("id", uuid_type, primary_key=True),
        sa.Column("user_id", uuid_type, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("analysis_id", uuid_type, sa.ForeignKey("document_analyses.id", ondelete="SET NULL"), nullable=True),
        sa.Column("provider", sa.String(64), nullable=False, server_default="openrouter"),
        sa.Column("model_name", sa.String(150), nullable=False),
        sa.Column("actual_provider", sa.String(100), nullable=True),
        sa.Column("prompt_tokens", sa.Integer(), nullable=True),
        sa.Column("completion_tokens", sa.Integer(), nullable=True),
        sa.Column("total_tokens", sa.Integer(), nullable=True),
        sa.Column("cost_usd", sa.Float(), nullable=True),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("error_code", sa.String(64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_ai_usage_logs_user_id", "ai_usage_logs", ["user_id"])
    op.create_index("ix_ai_usage_logs_user_created", "ai_usage_logs", ["user_id", "created_at"])

    # 9. Audit events (metadata only, never document text or secrets)
    op.create_table(
        "audit_events",
        sa.Column("id", uuid_type, primary_key=True),
        sa.Column("user_id", uuid_type, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("event_type", sa.String(80), nullable=False),
        sa.Column("resource_type", sa.String(40), nullable=True),
        sa.Column("resource_id", sa.String(64), nullable=True),
        sa.Column("event_metadata", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_audit_events_user_id", "audit_events", ["user_id"])
    op.create_index("ix_audit_events_event_type", "audit_events", ["event_type"])
    op.create_index("ix_audit_events_user_created", "audit_events", ["user_id", "created_at"])

    # Ensure postgres sequence/type compatibility check is unused variable free
    _ = bind


def downgrade() -> None:
    op.drop_index("ix_audit_events_user_created", table_name="audit_events")
    op.drop_index("ix_audit_events_event_type", table_name="audit_events")
    op.drop_index("ix_audit_events_user_id", table_name="audit_events")
    op.drop_table("audit_events")

    op.drop_index("ix_ai_usage_logs_user_created", table_name="ai_usage_logs")
    op.drop_index("ix_ai_usage_logs_user_id", table_name="ai_usage_logs")
    op.drop_table("ai_usage_logs")

    op.drop_index("ix_chat_messages_conv_created", table_name="chat_messages")
    op.drop_index("ix_chat_messages_user_id", table_name="chat_messages")
    op.drop_index("ix_chat_messages_conversation_id", table_name="chat_messages")
    op.drop_table("chat_messages")

    op.drop_index("ix_document_analyses_user_created", table_name="document_analyses")
    op.drop_index("ix_document_analyses_conversation_id", table_name="document_analyses")
    op.drop_index("ix_document_analyses_document_id", table_name="document_analyses")
    op.drop_index("ix_document_analyses_user_id", table_name="document_analyses")
    op.drop_table("document_analyses")

    op.drop_index("ix_chat_conversations_user_updated", table_name="chat_conversations")
    op.drop_index("ix_chat_conversations_user_id", table_name="chat_conversations")
    op.drop_table("chat_conversations")

    op.drop_index("ix_document_extractions_doc_created", table_name="document_extractions")
    op.drop_index("ix_document_extractions_user_id", table_name="document_extractions")
    op.drop_index("ix_document_extractions_document_id", table_name="document_extractions")
    op.drop_table("document_extractions")

    op.drop_index("ix_documents_storage_path", table_name="documents")
    op.drop_index("ix_documents_user_created", table_name="documents")
    op.drop_index("ix_documents_user_id", table_name="documents")
    op.drop_table("documents")

    with op.batch_alter_table("user_profiles") as batch_op:
        batch_op.drop_column("avatar_url")

    with op.batch_alter_table("users") as batch_op:
        batch_op.drop_index("ix_users_clerk_user_id")
        batch_op.add_column(sa.Column("password_hash", sa.String(255), nullable=False, server_default=""))
        batch_op.alter_column("email", existing_type=sa.String(320), nullable=False)
        batch_op.drop_column("clerk_user_id")
