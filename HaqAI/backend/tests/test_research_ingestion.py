from datetime import datetime, timedelta, timezone
import uuid
from pathlib import Path
import sys
import types

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, func, inspect, select, text

from app.config import get_settings
from app.dependencies import current_user, get_db
from app.ingestion_models import ResearchCandidateUrlKey, ResearchIngestionLog, ResearchSourceRegistry
from app.main import app
from app.models import Location, LocationKind, User, UserRole
from app.opportunity_models import Opportunity, OpportunityCategory, ResearchCandidate
from app.services.ingestion import (
    process_ingestion_log,
    queue_due_research_sources,
    requeue_transient_ingestion_failure,
)
from app.services.research import SearchProviderUnavailable, SourceCandidate, classify_source_domain


def _alembic_config(backend_dir: Path, db_url: str) -> Config:
    cfg = Config(str(backend_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend_dir / "migrations"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    return cfg


def test_division_migration_creates_30_divisions_and_reparents_districts(tmp_path, monkeypatch):
    get_settings.cache_clear()
    db_url = f"sqlite:///{tmp_path / 'divisions.db'}"
    monkeypatch.setenv("DATABASE_URL", db_url)
    backend_dir = Path(__file__).resolve().parents[1]
    cfg = _alembic_config(backend_dir, db_url)
    command.upgrade(cfg, "0006_locations_census_2023")
    command.upgrade(cfg, "0007_location_divisions")

    engine = create_engine(db_url)
    with engine.connect() as connection:
        assert connection.execute(
            text("SELECT count(*) FROM locations WHERE kind = 'division'")
        ).scalar_one() == 30
        counts = dict(
            connection.execute(
                text(
                    "SELECT province.code, count(division.id) "
                    "FROM locations province "
                    "LEFT JOIN locations division ON division.parent_id = province.id AND division.kind = 'division' "
                    "WHERE province.code IN ('PK-PB','PK-SD','PK-KP','PK-BA','PK-ICT') "
                    "GROUP BY province.code"
                )
            ).all()
        )
        assert counts == {"PK-BA": 8, "PK-ICT": 0, "PK-KP": 7, "PK-PB": 9, "PK-SD": 6}
        invalid_parents = connection.execute(
            text(
                "SELECT count(*) FROM locations district "
                "JOIN locations parent ON parent.id = district.parent_id "
                "WHERE district.kind = 'district' AND district.code NOT LIKE 'PK-ICT-D-%' "
                "AND parent.kind != 'division'"
            )
        ).scalar_one()
        assert invalid_parents == 0
        assert connection.execute(
            text("SELECT count(*) FROM locations WHERE kind = 'district'")
        ).scalar_one() == 136
        assert connection.execute(
            text("SELECT count(*) FROM locations WHERE kind = 'tehsil'")
        ).scalar_one() == 591
        district = connection.execute(
            text("SELECT name FROM locations WHERE code = 'PK-BA-D-KALAT'")
        ).scalar_one()
        division = connection.execute(
            text("SELECT name FROM locations WHERE code = 'PK-BA-V-KALAT'")
        ).scalar_one()
        assert (district, division) == ("Kalat", "Kalat")
        index_names = {index["name"] for index in inspect(connection).get_indexes("locations")}
        assert "ix_locations_parent_kind_name" in index_names
        assert "ix_locations_parent_name" not in index_names
    engine.dispose()

    # Downgrade must refuse to delete a division that is a saved user location.
    user_id = str(uuid.uuid4())
    engine = create_engine(db_url)
    with engine.begin() as connection:
        division_id = connection.execute(
            text("SELECT id FROM locations WHERE code = 'PK-BA-V-KALAT'")
        ).scalar_one()
        connection.execute(
            text(
                "INSERT INTO users (id, email, role, is_active) "
                "VALUES (:id, :email, 'citizen', 1)"
            ),
            {"id": user_id, "email": "division-ref@example.test"},
        )
        connection.execute(
            text(
                "INSERT INTO user_locations (user_id, location_id, location_type) "
                "VALUES (:user_id, :location_id, 'home')"
            ),
            {"user_id": user_id, "location_id": division_id},
        )
    with pytest.raises(RuntimeError, match="user_locations contains division references"):
        command.downgrade(cfg, "0006_locations_census_2023")
    with engine.begin() as connection:
        connection.execute(
            text("DELETE FROM user_locations WHERE user_id = :user_id"),
            {"user_id": user_id},
        )
        connection.execute(text("DELETE FROM users WHERE id = :user_id"), {"user_id": user_id})
    # Alembic opens its own connection; commit the fixture cleanup first so
    # the downgrade sees that the saved division reference has been removed.
    command.downgrade(cfg, "0006_locations_census_2023")
    with engine.connect() as connection:
        assert connection.execute(
            text("SELECT count(*) FROM locations WHERE kind = 'division'")
        ).scalar_one() == 0
        index_names = {index["name"] for index in inspect(connection).get_indexes("locations")}
        assert "ix_locations_parent_name" in index_names
        assert "ix_locations_parent_kind_name" not in index_names
    get_settings.cache_clear()


def test_research_ingestion_migration_seeds_disabled_sources_without_opportunities(tmp_path, monkeypatch):
    get_settings.cache_clear()
    db_url = f"sqlite:///{tmp_path / 'research_migration.db'}"
    monkeypatch.setenv("DATABASE_URL", db_url)
    backend_dir = Path(__file__).resolve().parents[1]
    cfg = _alembic_config(backend_dir, db_url)
    command.upgrade(cfg, "head")

    engine = create_engine(db_url)
    with engine.connect() as connection:
        sources = connection.execute(
            text("SELECT slug, domain, enabled FROM research_sources ORDER BY slug")
        ).all()
        assert sources == [
            ("bisp-official", "bisp.gov.pk", 0),
            ("hec-scholarships", "hec.gov.pk", 0),
            ("pass-programmes", "pass.gov.pk", 0),
        ]
        assert connection.execute(text("SELECT count(*) FROM opportunities")).scalar_one() == 0
        assert connection.execute(text("SELECT count(*) FROM research_candidates")).scalar_one() == 0
        assert connection.execute(text("SELECT count(*) FROM research_candidate_url_keys")).scalar_one() == 0
        assert {row[1] for row in connection.execute(text("PRAGMA table_info(research_sources)"))} >= {
            "enabled",
            "next_run_at",
        }
        assert {row[1] for row in connection.execute(text("PRAGMA table_info(research_ingestion_logs)"))} >= {
            "status",
            "attempt_count",
            "error_summary",
            "error_code",
            "finished_at",
        }
    engine.dispose()
    get_settings.cache_clear()


def _candidate(url: str, title: str = "Scholarship") -> SourceCandidate:
    from urllib.parse import urlsplit

    domain = urlsplit(url).hostname or "example.gov.pk"
    classification, official = classify_source_domain(domain)
    return SourceCandidate(
        title=title,
        url=url,
        domain=domain,
        content="Applications open for eligible students.",
        score=0.75,
        source_classification=classification,
        official_domain_candidate=official,
        retrieved_at=datetime(2026, 12, 12, tzinfo=timezone.utc),
        source_metadata={"provider": "test"},
    )


class FakeScopedProvider:
    def __init__(self, candidates):
        self.candidates = candidates
        self.calls = []

    def search(self, query, max_results=5, include_domains=None):
        self.calls.append((query, max_results, include_domains))
        return self.candidates[:max_results]


def test_ingestion_scopes_deduplicates_and_never_publishes(test_db_session):
    db, engine, _db_url = test_db_session
    source = ResearchSourceRegistry(
        slug="bisp-test",
        name="BISP test",
        base_url="https://bisp.gov.pk/",
        domain="bisp.gov.pk",
        query="support programme",
        enabled=True,
        interval_minutes=1440,
        max_results=5,
        next_run_at=datetime.now(timezone.utc) - timedelta(minutes=1),
    )
    category = OpportunityCategory(slug="ingestion-test", name="Ingestion test")
    db.add_all([source, category])
    db.commit()

    log = ResearchIngestionLog(
        source_id=source.id,
        query_snapshot=source.query,
        domain_snapshot=source.domain,
        max_results=5,
        trigger_type="manual",
        status="queued",
    )
    db.add(log)
    db.commit()
    provider = FakeScopedProvider(
        [
            _candidate("https://bisp.gov.pk/program?utm_source=test"),
            _candidate("https://www.bisp.gov.pk/program#section"),
            _candidate("https://example.com/out-of-scope"),
        ]
    )

    result = process_ingestion_log(db, log.id, provider)
    assert result is not None
    assert result.status == "succeeded"
    assert result.results_found == 3
    assert result.candidates_created == 1
    assert result.duplicates_skipped == 1
    assert result.out_of_scope_skipped == 1
    assert provider.calls == [("support programme", 5, ["bisp.gov.pk"])]
    candidate = db.scalar(select(ResearchCandidate))
    assert candidate is not None
    assert candidate.review_status == "candidate"
    assert candidate.source_registry_id == source.id
    assert db.scalar(select(func.count()).select_from(ResearchCandidateUrlKey)) == 1
    assert db.scalar(select(func.count()).select_from(Opportunity)) == 0

    due_ids = queue_due_research_sources(db, now=datetime.now(timezone.utc) + timedelta(days=2))
    assert len(due_ids) == 1
    scheduled = db.get(ResearchIngestionLog, due_ids[0])
    assert scheduled is not None and scheduled.trigger_type == "scheduled"
    assert source.next_run_at is not None
    engine.dispose()


def test_transient_ingestion_failure_is_sanitized_and_retryable(test_db_session):
    db, _engine, _db_url = test_db_session
    source = ResearchSourceRegistry(
        slug="transient-test",
        name="Transient test",
        base_url="https://bisp.gov.pk/",
        domain="bisp.gov.pk",
        query="support programme",
        enabled=False,
        interval_minutes=1440,
        max_results=5,
    )
    db.add(source)
    db.commit()
    log = ResearchIngestionLog(
        source_id=source.id,
        query_snapshot=source.query,
        domain_snapshot=source.domain,
        max_results=5,
        trigger_type="manual",
        status="queued",
    )
    db.add(log)
    db.commit()

    class FailingProvider:
        def search(self, query, max_results=5, include_domains=None):
            raise SearchProviderUnavailable("Web research service is temporarily unavailable")

    failed = process_ingestion_log(db, log.id, FailingProvider())
    assert failed is not None
    assert failed.status == "failed"
    assert failed.attempt_count == 1
    assert failed.error_code == "provider_unavailable"
    assert failed.error_summary == "Web research service is temporarily unavailable"
    assert requeue_transient_ingestion_failure(db, log.id) is True
    assert failed.status == "queued"
    assert failed.finished_at is None

    recovered = process_ingestion_log(db, log.id, FakeScopedProvider([]))
    assert recovered is not None
    assert recovered.status == "succeeded"
    assert recovered.attempt_count == 2
    assert recovered.error_code is None
    assert requeue_transient_ingestion_failure(db, log.id) is False


def test_transient_provider_retries_stop_after_four_attempts(test_db_session):
    db, _engine, _db_url = test_db_session
    source = ResearchSourceRegistry(
        slug="bounded-retry-test",
        name="Bounded retry test",
        base_url="https://bisp.gov.pk/",
        domain="bisp.gov.pk",
        query="support programme",
        interval_minutes=1440,
        max_results=5,
    )
    db.add(source)
    db.commit()
    log = ResearchIngestionLog(
        source_id=source.id,
        query_snapshot=source.query,
        domain_snapshot=source.domain,
        max_results=5,
        trigger_type="manual",
        status="queued",
    )
    db.add(log)
    db.commit()

    class FailingProvider:
        def search(self, query, max_results=5, include_domains=None):
            raise SearchProviderUnavailable("Web research service is temporarily unavailable")

    for expected_attempt in range(1, 5):
        failed = process_ingestion_log(db, log.id, FailingProvider())
        assert failed is not None and failed.status == "failed"
        assert failed.attempt_count == expected_attempt
        assert requeue_transient_ingestion_failure(db, log.id) is (expected_attempt < 4)


def test_research_source_admin_endpoints_reject_anonymous_requests(client):
    test_client, _db, _rsa_keys, _settings = client
    assert test_client.get("/api/v1/admin/research-sources").status_code == 401
    assert test_client.post(
        "/api/v1/admin/research-sources",
        json={"slug": "blocked", "name": "Blocked", "base_url": "https://bisp.gov.pk", "query": "help"},
    ).status_code == 401


def test_celery_task_registration_and_periodic_schedule():
    from app.celery_app import celery_app
    from app.tasks.ingestion import process_research_ingestion

    celery_app.loader.import_default_modules()
    registered = {name for name in celery_app.tasks if name.startswith("app.tasks.")}
    assert {
        "app.tasks.ingestion.enqueue_due_research_sources",
        "app.tasks.ingestion.process_research_ingestion",
        "app.tasks.account_deletion.process_account_deletion",
        "app.tasks.account_deletion.sweep_pending_account_deletions",
        "app.tasks.source_checks.check_official_opportunity_sources",
    } <= registered
    assert set(celery_app.conf.beat_schedule) == {
        "enqueue-due-research-sources",
        "sweep-pending-account-deletions",
        "check-official-opportunity-sources",
    }
    assert process_research_ingestion.max_retries == 3


@pytest.fixture()
def admin_source_api(client, monkeypatch):
    test_client, db, _rsa_keys, _settings = client
    admin = User(
        supabase_user_id=uuid.uuid4(),
        email="sources-admin@example.test",
        role=UserRole.admin,
        is_active=True,
    )
    db.add(admin)
    db.commit()
    db.refresh(admin)
    app.dependency_overrides[current_user] = lambda: admin

    class StubTaskResult:
        id = "stub-task-id"

    class StubTask:
        @staticmethod
        def delay(_log_id):
            return StubTaskResult()

    stub_tasks = types.ModuleType("app.tasks.ingestion")
    stub_tasks.process_research_ingestion = StubTask
    monkeypatch.setitem(sys.modules, "app.tasks.ingestion", stub_tasks)
    try:
        yield test_client, db, admin
    finally:
        app.dependency_overrides.pop(current_user, None)


def test_admin_source_management_and_manual_refresh(admin_source_api):
    test_client, db, _admin = admin_source_api
    payload = {
        "slug": "bisp-main",
        "name": "BISP official",
        "base_url": "https://www.bisp.gov.pk/",
        "query": "programmes and eligibility",
        "enabled": False,
        "interval_minutes": 1440,
        "max_results": 4,
    }
    created = test_client.post("/api/v1/admin/research-sources", json=payload)
    assert created.status_code == 201
    source = created.json()
    assert source["domain"] == "bisp.gov.pk"
    assert source["enabled"] is False

    listing = test_client.get("/api/v1/admin/research-sources?enabled=false&limit=10")
    assert listing.status_code == 200
    assert listing.json()["total"] == 1
    source_id = source["id"]

    refreshed = test_client.post(f"/api/v1/admin/research-sources/{source_id}/refresh")
    assert refreshed.status_code == 202
    log = refreshed.json()
    assert log["status"] == "queued"
    assert log["trigger_type"] == "manual"
    assert log["domain"] == "bisp.gov.pk"
    assert log["task_id"] == "stub-task-id"

    history = test_client.get(f"/api/v1/admin/research-sources/{source_id}/logs")
    assert history.status_code == 200
    assert history.json()["total"] == 1
    assert history.json()["items"][0]["id"] == log["id"]
    assert test_client.get(f"/api/v1/admin/research-ingestion-logs/{log['id']}").status_code == 200

    updated = test_client.patch(
        f"/api/v1/admin/research-sources/{source_id}",
        json={"enabled": True, "interval_minutes": 720},
    )
    assert updated.status_code == 200
    assert updated.json()["enabled"] is True
    assert updated.json()["next_run_at"] is not None
    disabled = test_client.delete(f"/api/v1/admin/research-sources/{source_id}")
    assert disabled.status_code == 200
    assert disabled.json()["enabled"] is False
    assert db.scalar(select(func.count()).select_from(ResearchIngestionLog)) == 1


def test_research_source_requires_https_and_bounded_schedule(admin_source_api):
    test_client, _db, _admin = admin_source_api
    bad_url = test_client.post(
        "/api/v1/admin/research-sources",
        json={"slug": "bad-url", "name": "Bad URL", "base_url": "http://bisp.gov.pk", "query": "help"},
    )
    assert bad_url.status_code == 422
    bad_interval = test_client.post(
        "/api/v1/admin/research-sources",
        json={
            "slug": "bad-interval",
            "name": "Bad interval",
            "base_url": "https://bisp.gov.pk/",
            "query": "help",
            "interval_minutes": 2,
        },
    )
    assert bad_interval.status_code == 422
