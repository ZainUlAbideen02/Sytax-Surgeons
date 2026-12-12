from datetime import date, datetime, timedelta, timezone
import uuid
from pathlib import Path

from alembic import command
from alembic.config import Config
import pytest
from sqlalchemy import create_engine, func, inspect, select, text
from sqlalchemy.orm import sessionmaker

from app.dependencies import current_user
from app.main import app
from app.models import Location, LocationKind, User, UserRole
from app.opportunity_models import (
    Opportunity,
    OpportunityCategory,
    OpportunitySource,
    OpportunityVerification,
    ResearchCandidate,
)
from app.routers.opportunities import get_search_provider
from app.services.research import (
    SearchProviderNotConfigured,
    SourceCandidate,
    TavilySearchProvider,
    classify_source_domain,
    identify_potential_conflicts,
    validate_https_source_url,
)


RETRIEVED_AT = datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc)


class FakeSearchProvider:
    def __init__(self, results: list[SourceCandidate] | None = None):
        self.results = results or []
        self.calls: list[tuple[str, int]] = []

    def search(self, query: str, max_results: int = 5) -> list[SourceCandidate]:
        self.calls.append((query, max_results))
        return self.results[:max_results]


def source_candidate(
    *,
    title: str = "Punjab Student Scholarship",
    url: str = "https://education.example.pk/scholarship",
    content: str = "Applications close on 31/12/2026. Grant Rs. 50,000.",
    score: float = 0.8,
) -> SourceCandidate:
    from urllib.parse import urlsplit

    domain = urlsplit(url).hostname or "education.example.pk"
    classification, official_candidate = classify_source_domain(domain)
    return SourceCandidate(
        title=title,
        url=url,
        domain=domain,
        content=content,
        score=score,
        source_classification=classification,
        official_domain_candidate=official_candidate,
        retrieved_at=RETRIEVED_AT,
        source_metadata={
            "provider": "test",
            "domain": domain,
            "source_classification": classification,
            "ranking_score": score,
        },
    )


@pytest.fixture()
def admin_api(client):
    test_client, db, _rsa_keys, _settings = client
    admin = User(
        supabase_user_id=uuid.uuid4(),
        email="schemes-admin@example.test",
        role=UserRole.admin,
        is_active=True,
    )
    db.add(admin)
    db.commit()
    db.refresh(admin)
    app.dependency_overrides[current_user] = lambda: admin
    try:
        yield test_client, db, admin
    finally:
        app.dependency_overrides.pop(current_user, None)
        app.dependency_overrides.pop(get_search_provider, None)


def make_category(db):
    category = OpportunityCategory(
        slug=f"test-category-{uuid.uuid4().hex[:8]}",
        name="Test education",
        sort_order=1,
        is_active=True,
    )
    db.add(category)
    db.commit()
    db.refresh(category)
    return category


def make_location(db, name: str, kind: LocationKind, parent_id=None):
    location = Location(
        id=uuid.uuid4(),
        name=name,
        code=f"TEST-{uuid.uuid4().hex[:8]}",
        kind=kind,
        parent_id=parent_id,
    )
    db.add(location)
    db.flush()
    return location


def make_opportunity(db, category, title: str, locations, *, verified=True):
    row = Opportunity(
        category_id=category.id,
        title=title,
        description=f"Description of {title}",
        benefits=["Documented benefit"],
        eligibility=["Documented eligibility"],
        required_documents=["CNIC"],
        application_procedure="Use the published application process.",
        deadline=date(2027, 1, 31),
        status="active",
        verification_status="verified" if verified else "unverified",
        verified_at=RETRIEVED_AT if verified else None,
        last_verified_at=RETRIEVED_AT if verified else None,
        locations=locations,
    )
    db.add(row)
    db.flush()
    if verified:
        db.add(
            OpportunitySource(
                opportunity_id=row.id,
                url=f"https://official.example.pk/{uuid.uuid4().hex}",
                domain="official.example.pk",
                title="Official notice",
                source_type="official",
                is_official=True,
            )
        )
    db.commit()
    db.refresh(row)
    return row


def test_https_url_validation_rejects_insecure_and_private_targets():
    normalized, domain = validate_https_source_url(" HTTPS://GOV.PK/program/?x=1#section ")
    assert normalized == "https://gov.pk/program/?x=1"
    assert domain == "gov.pk"
    for unsafe in (
        "http://example.gov.pk",
        "https://user:pass@example.gov.pk",
        "https://127.0.0.1/private",
        "https://service.local",
    ):
        with pytest.raises(ValueError):
            validate_https_source_url(unsafe)


def test_research_source_ranking_and_conflicting_claims():
    classification, is_candidate = classify_source_domain("dept.gov.pk")
    assert classification == "government_domain_candidate"
    assert is_candidate is True

    official = source_candidate(
        title="Punjab Student Scholarship",
        url="https://education.gov.pk/scholarship",
        content="Deadline 31/12/2026. Grant Rs. 50,000.",
        score=0.7,
    )
    secondary = source_candidate(
        title="Punjab Student Scholarship program",
        url="https://news.example.com/scholarship",
        content="Deadline 15/01/2027. Grant Rs. 25,000.",
        score=0.95,
    )
    conflicted = identify_potential_conflicts([official, secondary])
    assert official.official_domain_candidate is True
    assert official.score == 0.7  # ranking boost is applied by the Tavily adapter
    assert secondary.score == 0.95
    assert conflicted[0].potential_conflicts == (secondary.url,)
    assert conflicted[1].potential_conflicts == (official.url,)


def test_tavily_requires_backend_key(test_settings):
    test_settings.tavily_api_key = ""
    provider = TavilySearchProvider(test_settings)
    with pytest.raises(SearchProviderNotConfigured):
        provider.search("education scholarship")


def test_0004_migration_seeds_taxonomy_without_opportunity_rows(tmp_path, monkeypatch):
    database_url = f"sqlite:///{tmp_path / 'opportunity_migration.db'}"
    monkeypatch.setenv("DATABASE_URL", database_url)
    backend_dir = Path(__file__).resolve().parents[1]
    alembic_config = Config(str(backend_dir / "alembic.ini"))
    alembic_config.set_main_option("script_location", str(backend_dir / "migrations"))
    alembic_config.set_main_option("sqlalchemy.url", database_url)

    command.upgrade(alembic_config, "head")

    engine = create_engine(database_url)
    try:
        inspector = inspect(engine)
        tables = set(inspector.get_table_names())
        assert {
            "opportunity_categories",
            "opportunities",
            "opportunity_locations",
            "opportunity_sources",
            "opportunity_verifications",
            "saved_opportunities",
            "research_candidates",
        }.issubset(tables)
        with engine.connect() as connection:
            category_count = connection.execute(
                text("SELECT COUNT(*) FROM opportunity_categories")
            ).scalar_one()
            opportunity_count = connection.execute(
                text("SELECT COUNT(*) FROM opportunities")
            ).scalar_one()
        assert category_count == 10
        assert opportunity_count == 0
    finally:
        engine.dispose()


def test_public_directory_filters_unverified_and_matches_parent_chain_and_federal(client):
    test_client, db, _keys, _settings = client
    category = make_category(db)
    pakistan = make_location(db, "Pakistan test", LocationKind.country)
    punjab = make_location(db, "Punjab test", LocationKind.province, pakistan.id)
    district = make_location(db, "District Alpha", LocationKind.district, punjab.id)
    sibling = make_location(db, "District Beta", LocationKind.district, punjab.id)
    federal = make_location(db, "Federal / Nationwide", LocationKind.federal, pakistan.id)
    db.commit()

    province_covered = make_opportunity(db, category, "Province coverage", [punjab])
    district_covered = make_opportunity(db, category, "District Alpha coverage", [district])
    federal_covered = make_opportunity(db, category, "Federal coverage", [federal])
    sibling_only = make_opportunity(db, category, "Sibling district", [sibling])
    unverified = make_opportunity(db, category, "Unverified draft", [district], verified=False)

    response = test_client.get(
        "/api/v1/opportunities",
        params={"region_id": str(district.id), "status": "active"},
    )
    assert response.status_code == 200
    payload = response.json()
    ids = {item["id"] for item in payload["items"]}
    assert ids == {
        str(province_covered.id),
        str(district_covered.id),
        str(federal_covered.id),
    }
    assert str(sibling_only.id) not in ids
    assert str(unverified.id) not in ids
    assert payload["total"] == 3
    assert all(item["verification_status"] == "verified" for item in payload["items"])
    assert all(item["category"]["id"] == str(category.id) for item in payload["items"])
    assert any("Punjab test" in item["region_names"] for item in payload["items"])
    assert any("Federal / Nationwide" in item["region_names"] for item in payload["items"])
    province_payload = test_client.get(
        "/api/v1/opportunities",
        params={"region_id": str(punjab.id), "status": "active"},
    ).json()
    province_ids = {item["id"] for item in province_payload["items"]}
    assert province_ids == {
        str(province_covered.id),
        str(district_covered.id),
        str(sibling_only.id),
        str(federal_covered.id),
    }
    country_payload = test_client.get(
        "/api/v1/opportunities",
        params={"region_id": str(pakistan.id), "status": "active"},
    ).json()
    assert {item["id"] for item in country_payload["items"]} == {
        str(province_covered.id),
        str(district_covered.id),
        str(sibling_only.id),
        str(federal_covered.id),
    }

    detail = test_client.get(f"/api/v1/opportunities/{province_covered.id}")
    assert detail.status_code == 200
    assert detail.json()["category"]["slug"] == category.slug
    assert detail.json()["region_names"] == ["Punjab test"]
    assert test_client.get(f"/api/v1/opportunities/{unverified.id}").status_code == 404


def test_catalog_filters_support_status_level_funding_audience_and_metadata(client):
    test_client, db, _keys, _settings = client
    category = make_category(db)
    loan = make_opportunity(db, category, "Punjab business financing", [])
    loan.government_level = "provincial"
    loan.province = "Punjab"
    loan.funding_type = "loan"
    loan.amount_or_benefit = "Repayable loan; not a grant."
    loan.target_audience = ["entrepreneurs"]
    loan.keywords = ["small business", "financing"]
    loan.short_description = "Business financing for eligible Punjab applicants."
    loan.application_steps = ["Check the official portal.", "Submit the official online form."]
    loan.deadline = date.today() + timedelta(days=3)
    scholarship = make_opportunity(db, category, "National student scholarship", [])
    scholarship.government_level = "federal"
    scholarship.funding_type = "scholarship"
    scholarship.target_audience = ["students"]
    scholarship.status = "ongoing"
    db.commit()

    results = test_client.get("/api/v1/opportunities", params={"status": "closing_soon"}).json()
    assert {row["title"] for row in results["items"]} == {"Punjab business financing"}
    filtered = test_client.get("/api/v1/opportunities", params={
        "status": "all", "government_level": "provincial", "province": "Punjab",
        "funding_type": "loan", "audience": "entrepreneurs", "query": "small business",
    })
    assert filtered.status_code == 200
    item = filtered.json()["items"][0]
    assert item["slug"].startswith("opportunity-")
    assert item["short_description"] == "Business financing for eligible Punjab applicants."
    assert item["application_steps"][0] == "Check the official portal."
    assert item["funding_type"] == "loan"
    assert "National student scholarship" in {
        row["title"] for row in test_client.get("/api/v1/opportunities", params={"status": "ongoing"}).json()["items"]
    }


def test_seed_is_repeatable_and_preserves_existing_reviewed_edits(test_db_session, monkeypatch):
    from scripts import seed_government_opportunities as seed_script

    session, engine, _database_url = test_db_session
    catalogue_categories = sorted({item["category"] for item in seed_script.CATALOGUE})
    location_codes = sorted({code for item in seed_script.CATALOGUE for code in item["locations"]})
    session.add_all([
        OpportunityCategory(slug=slug, name=slug.replace("-", " ").title(), is_active=True)
        for slug in catalogue_categories
    ])
    location_kinds = {"PK-FED": LocationKind.federal, "PK-GB": LocationKind.territory}
    session.add_all([
        Location(name=code, code=code, kind=location_kinds.get(code, LocationKind.province))
        for code in location_codes
    ])
    session.commit()
    testing_factory = sessionmaker(bind=engine)
    monkeypatch.setattr(seed_script, "SessionLocal", testing_factory)

    inserted, skipped = seed_script.seed()
    assert inserted == len(seed_script.CATALOGUE)
    assert skipped == 0
    with testing_factory() as db:
        row = db.scalar(select(Opportunity).where(Opportunity.slug == "kpef-merit-cum-inaffordability-2026-27"))
        row.description = "Admin reviewed description."
        db.commit()

    inserted_again, skipped_again = seed_script.seed()
    assert inserted_again == 0
    assert skipped_again == len(seed_script.CATALOGUE)
    with testing_factory() as db:
        assert db.scalar(select(func.count()).select_from(Opportunity)) == len(seed_script.CATALOGUE)
        row = db.scalar(select(Opportunity).where(Opportunity.slug == "kpef-merit-cum-inaffordability-2026-27"))
        assert row.description == "Admin reviewed description."


def test_official_source_changes_are_queued_without_overwriting_scheme_data(client, monkeypatch):
    from app.services import source_checks

    test_client, db, _keys, _settings = client
    category = make_category(db)
    opportunity = make_opportunity(db, category, "Reviewed source scheme", [])
    source = db.query(OpportunitySource).filter_by(opportunity_id=opportunity.id).one()
    source.content_hash = "old-hash"
    source.last_checked_at = datetime.now(timezone.utc) - timedelta(days=15)
    db.commit()
    original_description = opportunity.description
    monkeypatch.setattr(source_checks, "_fetch_source", lambda url, domain: ("new-hash", domain))

    result = source_checks.check_due_opportunity_sources(db)
    db.refresh(opportunity)
    db.refresh(source)
    assert result == {"checked": 1, "changed": 1, "failed": 0}
    assert opportunity.description == original_description
    assert opportunity.verification_status == "needs_review"
    assert opportunity.source_review_pending is True
    assert source.change_pending is True
    assert db.query(OpportunityVerification).filter_by(
        opportunity_id=opportunity.id, verification_status="needs_review"
    ).count() == 1
    assert test_client.get(f"/api/v1/opportunities/{opportunity.id}").status_code == 404


def test_admin_create_requires_official_https_evidence_to_publish(admin_api):
    test_client, db, admin = admin_api
    category = make_category(db)
    payload = {
        "category_id": str(category.id),
        "title": "Verified program",
        "description": "A program described by a source.",
        "status": "active",
        "sources": [],
    }
    created = test_client.post("/api/v1/admin/opportunities", json=payload)
    assert created.status_code == 201
    opportunity_id = created.json()["id"]
    assert created.json()["verification_status"] == "unverified"
    assert test_client.get(f"/api/v1/opportunities/{opportunity_id}").status_code == 404

    no_source = test_client.post(
        f"/api/v1/admin/opportunities/{opportunity_id}/verification",
        json={"verification_status": "verified"},
    )
    assert no_source.status_code == 422
    conflicting = test_client.post(
        f"/api/v1/admin/opportunities/{opportunity_id}/verification",
        json={"verification_status": "conflicting", "notes": "Evidence needs reconciliation"},
    )
    assert conflicting.status_code == 201
    assert db.get(Opportunity, uuid.UUID(opportunity_id)).verification_status == "conflicting"

    bad_url_payload = {
        **payload,
        "title": "HTTP source rejected",
        "sources": [{"url": "http://example.gov.pk", "source_type": "official", "is_official": True}],
    }
    assert test_client.post("/api/v1/admin/opportunities", json=bad_url_payload).status_code == 422

    bad_label_payload = {
        **payload,
        "title": "Incorrect source classification rejected",
        "sources": [{"url": "https://example.gov.pk", "source_type": "secondary", "is_official": True}],
    }
    assert test_client.post("/api/v1/admin/opportunities", json=bad_label_payload).status_code == 422

    patched = test_client.patch(
        f"/api/v1/admin/opportunities/{opportunity_id}",
        json={
            "sources": [
                {
                    "url": "https://department.gov.pk/program",
                    "title": "Department notice",
                    "source_type": "official",
                    "is_official": True,
                }
            ]
        },
    )
    assert patched.status_code == 200
    verified = test_client.post(
        f"/api/v1/admin/opportunities/{opportunity_id}/verification",
        json={"verification_status": "verified", "notes": "Checked against department notice"},
    )
    assert verified.status_code == 201
    assert verified.json()["verified_by"] == str(admin.id)
    assert verified.json()["verified_at"]
    row = db.get(Opportunity, uuid.UUID(opportunity_id))
    assert row.verification_status == "verified"
    assert [item.verification_status for item in row.verifications] == ["verified", "conflicting"]
    assert test_client.get(f"/api/v1/opportunities/{opportunity_id}").status_code == 200

    changed = test_client.patch(
        f"/api/v1/admin/opportunities/{opportunity_id}",
        json={"description": "Material facts changed"},
    )
    assert changed.status_code == 200
    assert changed.json()["verification_status"] == "needs_review"
    assert test_client.get(f"/api/v1/opportunities/{opportunity_id}").status_code == 404


def test_admin_can_review_drafts_and_manage_categories(admin_api):
    test_client, db, _admin = admin_api
    category = make_category(db)
    verified = make_opportunity(db, category, "Published opportunity", [])
    draft = make_opportunity(db, category, "Draft opportunity", [], verified=False)

    review_queue = test_client.get(
        "/api/v1/admin/opportunities",
        params={"verification_status": "unverified"},
    )
    assert review_queue.status_code == 200
    queue_ids = {item["id"] for item in review_queue.json()["items"]}
    assert queue_ids == {str(draft.id)}
    assert review_queue.json()["items"][0]["category"]["slug"] == category.slug

    all_opportunities = test_client.get(
        "/api/v1/admin/opportunities",
        params={"verification_status": "all", "status": "all", "category": category.slug},
    )
    assert all_opportunities.status_code == 200
    assert {item["id"] for item in all_opportunities.json()["items"]} == {
        str(verified.id),
        str(draft.id),
    }

    create_category = test_client.post(
        "/api/v1/admin/opportunity-categories",
        json={
            "slug": "skills-and-training",
            "name": "Skills and training",
            "description": "Training opportunities",
            "sort_order": 11,
            "is_active": True,
        },
    )
    assert create_category.status_code == 201
    category_id = create_category.json()["id"]
    assert create_category.json()["is_active"] is True

    update_category = test_client.patch(
        f"/api/v1/admin/opportunity-categories/{category_id}",
        json={"is_active": False, "sort_order": 12},
    )
    assert update_category.status_code == 200
    assert update_category.json()["is_active"] is False
    public_categories = test_client.get("/api/v1/opportunities/categories")
    assert public_categories.status_code == 200
    assert category_id not in {item["id"] for item in public_categories.json()}
    admin_categories = test_client.get("/api/v1/admin/opportunity-categories")
    assert admin_categories.status_code == 200
    assert category_id in {item["id"] for item in admin_categories.json()}


def test_saved_opportunities_are_user_scoped_and_only_verified(client):
    test_client, db, _keys, _settings = client
    category = make_category(db)
    verified = make_opportunity(db, category, "Saveable program", [])
    draft = make_opportunity(db, category, "Unverified program", [], verified=False)
    alice = User(
        supabase_user_id=uuid.uuid4(),
        email="alice-saved@example.test",
        role=UserRole.citizen,
        is_active=True,
    )
    bob = User(
        supabase_user_id=uuid.uuid4(),
        email="bob-saved@example.test",
        role=UserRole.citizen,
        is_active=True,
    )
    db.add_all([alice, bob])
    db.commit()
    app.dependency_overrides[current_user] = lambda: alice
    try:
        assert test_client.put(f"/api/v1/opportunities/{verified.id}/saved").status_code == 200
        assert test_client.put(f"/api/v1/opportunities/{draft.id}/saved").status_code == 404
        saved = test_client.get("/api/v1/saved-opportunities")
        assert saved.status_code == 200
        assert [item["id"] for item in saved.json()["items"]] == [str(verified.id)]

        app.dependency_overrides[current_user] = lambda: bob
        assert test_client.get("/api/v1/saved-opportunities").json()["items"] == []

        app.dependency_overrides[current_user] = lambda: alice
        assert test_client.delete(f"/api/v1/opportunities/{verified.id}/saved").status_code == 204
        assert test_client.get("/api/v1/saved-opportunities").json()["items"] == []
    finally:
        app.dependency_overrides.pop(current_user, None)


def test_research_search_is_authenticated_query_only_and_admin_results_stay_candidates(admin_api):
    test_client, db, _admin = admin_api
    provider = FakeSearchProvider(
        [
            source_candidate(
                title="Punjab Scholarship",
                url="https://scholarship.gov.pk/program",
                content="Apply by 31/12/2026. Rs. 20,000 grant.",
            ),
            source_candidate(
                title="Punjab Scholarship Program",
                url="https://education.example.com/program",
                content="Apply by 15/01/2027. Rs. 30,000 grant.",
            ),
        ]
    )
    app.dependency_overrides[get_search_provider] = lambda: provider
    response = test_client.post(
        "/api/v1/research/search",
        json={"query": "  Punjab   scholarship ", "max_results": 3},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["query"] == "Punjab scholarship"
    assert data["items"][0]["official_domain_candidate"] is True
    assert data["items"][0]["retrieved_at"]
    assert data["items"][0]["source_metadata"]["provider"] == "test"
    assert provider.calls == [("Punjab scholarship", 3)]
    assert test_client.post(
        "/api/v1/research/search",
        json={"query": "Punjab scholarship", "pasted_text": "untrusted document"},
    ).status_code == 422

    before = db.query(Opportunity).count()
    admin_response = test_client.post(
        "/api/v1/admin/research",
        json={"query": "Punjab scholarship", "max_results": 3},
    )
    assert admin_response.status_code == 200
    assert {item["review_status"] for item in admin_response.json()["items"]} == {"conflicting"}
    assert db.query(ResearchCandidate).count() == 2
    assert all(candidate.potential_conflicts for candidate in db.query(ResearchCandidate).all())
    assert db.query(Opportunity).count() == before
