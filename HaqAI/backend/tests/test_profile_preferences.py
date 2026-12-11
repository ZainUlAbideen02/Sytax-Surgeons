from pathlib import Path
import uuid

from alembic import command
from alembic.config import Config
from fastapi import Depends
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.main import app
from app.models import User, UserProfile
from app.opportunity_models import OpportunityCategory
from app.profile_models import UserInterestCategory
from app.dependencies import current_user


def test_profile_preferences_accept_active_categories_and_clear_values(tmp_path):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'profile-preferences.db'}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    user_id = uuid.uuid4()
    active_category_id = uuid.uuid4()
    inactive_category_id = uuid.uuid4()
    with factory() as db:
        user = User(id=user_id, supabase_user_id=uuid.uuid4(), email="profile@example.com")
        user.profile = UserProfile(display_name="Profile")
        db.add_all(
            [
                user,
                OpportunityCategory(
                    id=active_category_id,
                    slug="active-category",
                    name="Active category",
                    is_active=True,
                    sort_order=1,
                ),
                OpportunityCategory(
                    id=inactive_category_id,
                    slug="inactive-category",
                    name="Inactive category",
                    is_active=False,
                    sort_order=2,
                ),
            ]
        )
        db.commit()

    def override_db():
        with factory() as db:
            yield db

    def override_user(db=Depends(get_db)):
        return db.get(User, user_id)

    original_overrides = dict(app.dependency_overrides)
    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[current_user] = override_user
    try:
        with TestClient(app) as client:
            initial = client.get("/api/v1/profile")
            assert initial.status_code == 200
            assert initial.json()["city_locality"] is None
            assert initial.json()["interest_category_ids"] == []

            updated = client.put(
                "/api/v1/profile",
                json={
                    "city_locality": "  Gulberg, Lahore  ",
                    "interest_category_ids": [str(active_category_id)],
                },
            )
            assert updated.status_code == 200
            assert updated.json()["city_locality"] == "Gulberg, Lahore"
            assert updated.json()["interest_category_ids"] == [str(active_category_id)]

            invalid = client.put(
                "/api/v1/profile",
                json={"interest_category_ids": [str(inactive_category_id)]},
            )
            assert invalid.status_code == 422

            with factory() as db:
                assert db.get(UserProfile, db.get(User, user_id).profile.id).city_locality == "Gulberg, Lahore"
                assert db.query(UserInterestCategory).filter_by(user_id=user_id).count() == 1

            cleared = client.put(
                "/api/v1/profile",
                json={"city_locality": None, "interest_category_ids": []},
            )
            assert cleared.status_code == 200
            assert cleared.json()["city_locality"] is None
            assert cleared.json()["interest_category_ids"] == []
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(original_overrides)
        engine.dispose()


def test_account_deletion_and_profile_migrations_are_sqlite_portable(tmp_path, monkeypatch):
    db_url = f"sqlite:///{tmp_path / 'phase4-migrations.db'}"
    monkeypatch.setenv("DATABASE_URL", db_url)
    backend_dir = Path(__file__).resolve().parents[1]
    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_dir / "migrations"))
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)

    command.upgrade(alembic_cfg, "0010_profile_preferences")
    engine = create_engine(db_url)
    inspector = inspect(engine)
    assert "account_deletion_requests" in inspector.get_table_names()
    assert "user_interest_categories" in inspector.get_table_names()
    assert "city_locality" in {column["name"] for column in inspector.get_columns("user_profiles")}
    assert {fk["referred_table"] for fk in inspector.get_foreign_keys("user_interest_categories")} == {
        "users",
        "opportunity_categories",
    }
    engine.dispose()
