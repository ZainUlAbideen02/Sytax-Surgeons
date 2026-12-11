"""Add controlled research sources and ingestion audit trail.

Revision ID: 0008_research_ingestion
Revises: 0007_location_divisions
"""

from datetime import datetime, timezone
from pathlib import Path
import uuid
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from alembic import op
import sqlalchemy as sa


revision = "0008_research_ingestion"
down_revision = "0007_location_divisions"
branch_labels = None
depends_on = None


def _uuid(value: str) -> uuid.UUID:
    return uuid.uuid5(uuid.NAMESPACE_URL, value)


def _seed_rows():
    # Conservative source registry; disabled until an administrator opts in.
    definitions = [
        {
            "slug": "bisp-official",
            "name": "Benazir Income Support Programme",
            "base_url": "https://bisp.gov.pk/",
            "domain": "bisp.gov.pk",
            "query": "programmes assistance eligibility application announcements",
            "category_slug": "financial-assistance",
        },
        {
            "slug": "hec-scholarships",
            "name": "Higher Education Commission scholarships",
            "base_url": "https://www.hec.gov.pk/english/services/students/HRD/Pages/Active-Scholarships.aspx",
            "domain": "hec.gov.pk",
            "query": "scholarships grants financial assistance application announcements",
            "category_slug": "scholarships-education",
        },
        {
            "slug": "pass-programmes",
            "name": "Ministry of Poverty Alleviation and Social Safety",
            "base_url": "https://www.pass.gov.pk/",
            "domain": "pass.gov.pk",
            "query": "programmes poverty alleviation social safety eligibility announcements",
            "category_slug": "social-welfare",
        },
    ]
    return [
        {
            "id": _uuid(f"https://dastak.pk/research-sources/{item['slug']}"),
            "slug": item["slug"],
            "name": item["name"],
            "base_url": item["base_url"],
            "domain": item["domain"],
            "query": item["query"],
            "category_id": _uuid(f"https://dastak.pk/categories/{item['category_slug']}"),
            "enabled": False,
            "interval_minutes": 1440,
            "max_results": 5,
            "next_run_at": None,
            "last_run_at": None,
            "created_by": None,
            "updated_by": None,
            "created_at": datetime.now(timezone.utc),
            "updated_at": datetime.now(timezone.utc),
        }
        for item in definitions
    ]


def _candidate_key(url: str) -> str | None:
    try:
        parsed = urlsplit(url.strip())
        host = parsed.hostname
        if parsed.scheme.lower() != "https" or not host or parsed.username or parsed.password:
            return None
        host = host.encode("idna").decode("ascii").lower().rstrip(".").removeprefix("www.")
        query = [
            (key, value)
            for key, value in parse_qsl(parsed.query, keep_blank_values=True)
            if not key.casefold().startswith("utm_")
            and key.casefold() not in {"fbclid", "gclid", "mc_cid", "mc_eid"}
        ]
        query.sort()
        path = parsed.path.rstrip("/") or "/"
        return urlunsplit(("https", host, path, urlencode(query), ""))
    except (ValueError, UnicodeError, AttributeError):
        return None


def _backfill_candidate_url_keys(connection, uuid_type, datetime_type) -> None:
    candidates = sa.table(
        "research_candidates",
        sa.column("id", uuid_type),
        sa.column("url", sa.String(2048)),
        sa.column("created_at", datetime_type),
    )
    keys = sa.table(
        "research_candidate_url_keys",
        sa.column("normalized_url", sa.String(2048)),
        sa.column("candidate_id", uuid_type),
    )
    rows = connection.execute(
        sa.select(candidates.c.id, candidates.c.url)
        .order_by(candidates.c.created_at, candidates.c.id)
    ).all()
    first_by_url: dict[str, uuid.UUID | str] = {}
    for row in rows:
        normalized = _candidate_key(row.url)
        if normalized and normalized not in first_by_url:
            first_by_url[normalized] = row.id
    if first_by_url:
        op.bulk_insert(
            keys,
            [
                {"normalized_url": normalized, "candidate_id": candidate_id}
                for normalized, candidate_id in first_by_url.items()
            ],
        )


def _lock_down_registry_tables(connection) -> None:
    if connection.dialect.name != "postgresql":
        return
    op.execute(
        """
        DO $dastak$
        DECLARE table_name text;
        BEGIN
          FOREACH table_name IN ARRAY ARRAY[
            'research_sources',
            'research_ingestion_logs',
            'research_candidate_url_keys'
          ] LOOP
            EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', table_name);
            EXECUTE format('REVOKE ALL ON TABLE public.%I FROM PUBLIC', table_name);
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
              EXECUTE format('REVOKE ALL ON TABLE public.%I FROM anon', table_name);
            END IF;
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
              EXECUTE format('REVOKE ALL ON TABLE public.%I FROM authenticated', table_name);
            END IF;
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'service_role') THEN
              EXECUTE format(
                'GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.%I TO service_role',
                table_name
              );
            END IF;
          END LOOP;
          IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'service_role') THEN
            GRANT USAGE ON SCHEMA public TO service_role;
          END IF;
        END
        $dastak$;
        """
    )


def upgrade() -> None:
    uuid_type = sa.Uuid(as_uuid=True)
    connection = op.get_bind()
    op.create_table(
        "research_sources",
        sa.Column("id", uuid_type, primary_key=True, nullable=False),
        sa.Column("slug", sa.String(length=80), nullable=False, unique=True),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("base_url", sa.String(length=2048), nullable=False),
        sa.Column("domain", sa.String(length=255), nullable=False),
        sa.Column("query", sa.String(length=300), nullable=False),
        sa.Column(
            "category_id",
            uuid_type,
            sa.ForeignKey("opportunity_categories.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "location_id",
            uuid_type,
            sa.ForeignKey("locations.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("interval_minutes", sa.Integer(), nullable=False, server_default="1440"),
        sa.Column("max_results", sa.Integer(), nullable=False, server_default="5"),
        sa.Column("next_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", uuid_type, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("updated_by", uuid_type, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "interval_minutes >= 60 AND interval_minutes <= 10080",
            name="ck_research_sources_interval",
        ),
        sa.CheckConstraint("max_results >= 1 AND max_results <= 10", name="ck_research_sources_max_results"),
        sa.CheckConstraint("lower(base_url) LIKE 'https://%'", name="ck_research_sources_https_url"),
    )
    op.create_index("ix_research_sources_due", "research_sources", ["enabled", "next_run_at"])
    op.create_index("ix_research_sources_category", "research_sources", ["category_id"])
    op.create_index("ix_research_sources_location", "research_sources", ["location_id"])

    op.create_table(
        "research_ingestion_logs",
        sa.Column("id", uuid_type, primary_key=True, nullable=False),
        sa.Column(
            "source_id",
            uuid_type,
            sa.ForeignKey("research_sources.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("requested_by", uuid_type, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("task_id", sa.String(length=255), nullable=True),
        sa.Column("query_snapshot", sa.String(length=300), nullable=False),
        sa.Column("domain_snapshot", sa.String(length=255), nullable=False),
        sa.Column("max_results", sa.Integer(), nullable=False, server_default="5"),
        sa.Column("trigger_type", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="queued"),
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("scheduled_for", sa.DateTime(timezone=True), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("results_found", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("candidates_created", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("duplicates_skipped", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("out_of_scope_skipped", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_summary", sa.Text(), nullable=True),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "status IN ('queued', 'running', 'succeeded', 'failed')",
            name="ck_research_ingestion_logs_status",
        ),
        sa.CheckConstraint(
            "trigger_type IN ('manual', 'scheduled')",
            name="ck_research_ingestion_logs_trigger",
        ),
        sa.CheckConstraint("max_results >= 1 AND max_results <= 10", name="ck_research_ingestion_logs_max_results"),
        sa.CheckConstraint(
            "attempt_count >= 0 AND attempt_count <= 4",
            name="ck_research_ingestion_logs_attempt_count",
        ),
    )
    op.create_index(
        "ix_research_ingestion_logs_source_created",
        "research_ingestion_logs",
        ["source_id", "created_at"],
    )
    op.create_index(
        "ix_research_ingestion_logs_status_created",
        "research_ingestion_logs",
        ["status", "created_at"],
    )

    with op.batch_alter_table("research_candidates") as batch_op:
        batch_op.add_column(sa.Column("source_registry_id", uuid_type, nullable=True))
        batch_op.create_foreign_key(
            "fk_research_candidates_source_registry",
            "research_sources",
            ["source_registry_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.add_column(sa.Column("ingestion_log_id", uuid_type, nullable=True))
        batch_op.create_foreign_key(
            "fk_research_candidates_ingestion_log",
            "research_ingestion_logs",
            ["ingestion_log_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_index(
            "ix_research_candidates_source_registry",
            ["source_registry_id", "retrieved_at"],
        )
        batch_op.create_index("ix_research_candidates_ingestion_log", ["ingestion_log_id"])

    op.create_table(
        "research_candidate_url_keys",
        sa.Column("normalized_url", sa.String(length=2048), primary_key=True, nullable=False),
        sa.Column(
            "candidate_id",
            uuid_type,
            sa.ForeignKey("research_candidates.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
    )
    _backfill_candidate_url_keys(connection, uuid_type, sa.DateTime(timezone=True))

    categories = sa.table(
        "opportunity_categories",
        sa.column("id", uuid_type),
    )
    source_table = sa.table(
        "research_sources",
        sa.column("id", uuid_type),
        sa.column("slug", sa.String()),
        sa.column("name", sa.String()),
        sa.column("base_url", sa.String()),
        sa.column("domain", sa.String()),
        sa.column("query", sa.String()),
        sa.column("category_id", uuid_type),
        sa.column("enabled", sa.Boolean()),
        sa.column("interval_minutes", sa.Integer()),
        sa.column("max_results", sa.Integer()),
        sa.column("next_run_at", sa.DateTime(timezone=True)),
        sa.column("last_run_at", sa.DateTime(timezone=True)),
        sa.column("created_by", uuid_type),
        sa.column("updated_by", uuid_type),
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )
    expected_categories = {
        _uuid("https://dastak.pk/categories/" + slug)
        for slug in ("financial-assistance", "scholarships-education", "social-welfare")
    }
    existing_categories = set(
        connection.execute(sa.select(categories.c.id)).scalars().all()
    )
    missing = expected_categories - existing_categories
    if missing:
        raise RuntimeError("Opportunity taxonomy categories must exist before seeding source registry")
    op.bulk_insert(source_table, _seed_rows())
    _lock_down_registry_tables(connection)


def downgrade() -> None:
    op.execute(
        """
        DO $dastak$
        DECLARE table_name text;
        BEGIN
          FOREACH table_name IN ARRAY ARRAY[
            'research_sources',
            'research_ingestion_logs',
            'research_candidate_url_keys'
          ] LOOP
            IF to_regclass(format('public.%I', table_name)) IS NOT NULL THEN
              EXECUTE format('DISABLE ROW LEVEL SECURITY ON TABLE public.%I', table_name);
            END IF;
          END LOOP;
        END
        $dastak$;
        """
    ) if op.get_bind().dialect.name == "postgresql" else None
    op.drop_table("research_candidate_url_keys")
    with op.batch_alter_table("research_candidates") as batch_op:
        batch_op.drop_index("ix_research_candidates_ingestion_log")
        batch_op.drop_index("ix_research_candidates_source_registry")
        batch_op.drop_constraint("fk_research_candidates_ingestion_log", type_="foreignkey")
        batch_op.drop_column("ingestion_log_id")
        batch_op.drop_constraint("fk_research_candidates_source_registry", type_="foreignkey")
        batch_op.drop_column("source_registry_id")
    op.drop_index("ix_research_ingestion_logs_status_created", table_name="research_ingestion_logs")
    op.drop_index("ix_research_ingestion_logs_source_created", table_name="research_ingestion_logs")
    op.drop_table("research_ingestion_logs")
    op.drop_index("ix_research_sources_location", table_name="research_sources")
    op.drop_index("ix_research_sources_category", table_name="research_sources")
    op.drop_index("ix_research_sources_due", table_name="research_sources")
    op.drop_table("research_sources")
