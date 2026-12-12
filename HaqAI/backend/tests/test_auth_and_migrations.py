import base64
from datetime import timedelta
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import SimpleNamespace
import uuid

from alembic import command
from alembic.config import Config
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from fastapi import Depends
import httpx
import jwt
from sqlalchemy import create_engine, inspect, text

import app.dependencies as auth_dependencies
from app.dependencies import require_roles
from app.main import app
from app.models import User, UserProfile, UserRole
from app.security import SupabaseAuthError, SupabaseAuthUser, jwks_client, verify_supabase_access_token
from tests.conftest import mint_supabase_jwt


def test_alembic_upgrade_preserves_phase1_records(tmp_path: Path, monkeypatch) -> None:
    db_file = tmp_path / "migration_test.db"
    db_url = f"sqlite:///{db_file}"
    monkeypatch.setenv("DATABASE_URL", db_url)

    backend_dir = Path(__file__).resolve().parents[1]
    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_dir / "migrations"))
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(alembic_cfg, "0001_phase1_foundation")

    engine = create_engine(db_url)
    legacy_user_id = str(uuid.uuid4())
    legacy_profile_id = str(uuid.uuid4())
    with engine.begin() as conn:
        loc_row = conn.execute(text("SELECT id FROM locations WHERE code = 'PK-PB'")).first()
        assert loc_row is not None
        loc_id = loc_row[0]
        conn.execute(
            text(
                "INSERT INTO users (id, email, password_hash, role, is_active) "
                "VALUES (:id, :email, :pw, 'citizen', 1)"
            ),
            {"id": legacy_user_id, "email": "phase1@example.com", "pw": "$argon2id$legacy"},
        )
        conn.execute(
            text(
                "INSERT INTO user_profiles (id, user_id, display_name, preferred_language) "
                "VALUES (:id, :uid, 'Phase 1 User', 'ur')"
            ),
            {"id": legacy_profile_id, "uid": legacy_user_id},
        )
        conn.execute(
            text(
                "INSERT INTO user_locations (user_id, location_id, location_type) "
                "VALUES (:uid, :lid, 'home')"
            ),
            {"uid": legacy_user_id, "lid": loc_id},
        )

    command.upgrade(alembic_cfg, "head")

    inspector = inspect(engine)
    user_cols = {col["name"] for col in inspector.get_columns("users")}
    assert "supabase_user_id" in user_cols
    assert "clerk_user_id" not in user_cols
    assert "password_hash" not in user_cols
    tables = set(inspector.get_table_names())
    assert {
        "documents",
        "document_extractions",
        "chat_conversations",
        "document_analyses",
        "chat_messages",
        "ai_usage_logs",
        "audit_events",
    }.issubset(tables)

    with engine.connect() as conn:
        preserved_user = conn.execute(
            text("SELECT email, supabase_user_id FROM users WHERE id = :id"),
            {"id": legacy_user_id},
        ).first()
        assert preserved_user is not None
        assert preserved_user[0] == "phase1@example.com"
        assert preserved_user[1] is None
        preserved_profile = conn.execute(
            text("SELECT display_name, preferred_language FROM user_profiles WHERE user_id = :id"),
            {"id": legacy_user_id},
        ).first()
        assert preserved_profile == ("Phase 1 User", "ur")
        preserved_loc = conn.execute(
            text("SELECT location_id FROM user_locations WHERE user_id = :uid"),
            {"uid": legacy_user_id},
        ).first()
        assert preserved_loc is not None

    engine.dispose()


def test_supabase_rls_revision_skips_sqlite_supabase_sql(tmp_path: Path, monkeypatch) -> None:
    db_url = f"sqlite:///{tmp_path / 'rls_skip_test.db'}"
    monkeypatch.setenv("DATABASE_URL", db_url)
    backend_dir = Path(__file__).resolve().parents[1]
    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_dir / "migrations"))
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(alembic_cfg, "0004_opportunities")

    engine = create_engine(db_url)
    with engine.connect() as conn:
        before_objects = set(
            conn.execute(
                text(
                    "SELECT type, name FROM sqlite_master "
                    "WHERE type IN ('table', 'index', 'view', 'trigger') AND name NOT LIKE 'sqlite_%'"
                )
            ).all()
        )

    command.upgrade(alembic_cfg, "0005_supabase_rls")

    with engine.connect() as conn:
        after_objects = set(
            conn.execute(
                text(
                    "SELECT type, name FROM sqlite_master "
                    "WHERE type IN ('table', 'index', 'view', 'trigger') AND name NOT LIKE 'sqlite_%'"
                )
            ).all()
        )
        version = conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
    assert version == "0005_supabase_rls"
    assert after_objects == before_objects
    engine.dispose()


def test_supabase_rls_downgrade_keeps_tables_fail_closed(monkeypatch) -> None:
    migration_path = Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0005_supabase_rls.py"
    spec = spec_from_file_location("supabase_rls_migration_for_test", migration_path)
    assert spec is not None and spec.loader is not None
    migration = module_from_spec(spec)
    spec.loader.exec_module(migration)

    statements: list[str] = []

    class FakeResult:
        def first(self):
            return None

    class FakePostgresConnection:
        dialect = SimpleNamespace(name="postgresql")

        def scalar(self, statement, params=None):
            if "to_regprocedure('auth.uid()')" in str(statement):
                return True
            return False

        def execute(self, statement):
            return FakeResult()

        def exec_driver_sql(self, statement):
            statements.append(statement)

    monkeypatch.setattr(migration.op, "get_bind", lambda: FakePostgresConnection())
    migration.downgrade()

    policy_drops = [statement for statement in statements if "DROP POLICY" in statement]
    function_drops = [statement for statement in statements if "DROP FUNCTION" in statement]
    assert policy_drops and all("dastak_0005_" in statement for statement in policy_drops)
    assert function_drops and all("dastak_0005_" in statement for statement in function_drops)
    assert not any("DISABLE ROW LEVEL SECURITY" in statement for statement in statements)


def test_supabase_jwt_validation_and_rotation(test_settings, rsa_keys, monkeypatch) -> None:
    keys = {"test-kid-1": rsa_keys["jwk1"]}
    monkeypatch.setattr(jwks_client, "_fetch_jwks", lambda url: dict(keys))

    token = mint_supabase_jwt(rsa_keys["priv1"], kid="test-kid-1")
    claims = verify_supabase_access_token(token, test_settings)
    assert str(claims.supabase_user_id) == "00000000-0000-4000-8000-000000000001"
    assert claims.email == "alice@example.com"

    # A new key is picked up immediately when its kid is missing from the cache.
    keys["test-kid-2"] = rsa_keys["jwk2"]
    rotated_id = str(uuid.uuid4())
    rotated = mint_supabase_jwt(rsa_keys["priv2"], kid="test-kid-2", sub=rotated_id)
    assert str(verify_supabase_access_token(rotated, test_settings).supabase_user_id) == rotated_id

    expired = mint_supabase_jwt(
        rsa_keys["priv1"], kid="test-kid-1", expires_delta=timedelta(minutes=-5)
    )
    wrong_issuer = mint_supabase_jwt(rsa_keys["priv1"], kid="test-kid-1", issuer="https://evil.example")
    wrong_audience = mint_supabase_jwt(rsa_keys["priv1"], kid="test-kid-1", audience="other-app")
    invalid_subject = mint_supabase_jwt(rsa_keys["priv1"], kid="test-kid-1", sub="not-a-uuid")
    for invalid_token in (expired, wrong_issuer, wrong_audience, invalid_subject):
        try:
            verify_supabase_access_token(invalid_token, test_settings)
            assert False, "Expected Supabase token validation to fail"
        except SupabaseAuthError:
            pass


def test_supabase_eddsa_jwks_token_is_verified(test_settings, monkeypatch) -> None:
    private_key = Ed25519PrivateKey.generate()
    public_bytes = private_key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    jwk = {
        "kty": "OKP",
        "crv": "Ed25519",
        "use": "sig",
        "alg": "EdDSA",
        "kid": "test-eddsa",
        "x": base64.urlsafe_b64encode(public_bytes).rstrip(b"=").decode("ascii"),
    }
    monkeypatch.setattr(jwks_client, "_fetch_jwks", lambda url: {"test-eddsa": jwk})
    subject = str(uuid.uuid4())
    token = mint_supabase_jwt(
        private_key,
        kid="test-eddsa",
        sub=subject,
        algorithm="EdDSA",
    )

    claims = verify_supabase_access_token(token, test_settings)

    assert str(claims.supabase_user_id) == subject


class _AuthUserResponse:
    status_code = 200

    def __init__(self, payload: dict) -> None:
        self.payload = payload

    def json(self) -> dict:
        return self.payload


def test_hs256_and_missing_jwks_use_supabase_auth_user(test_settings, rsa_keys, monkeypatch) -> None:
    expected_id = uuid.uuid4()
    auth_payload = {
        "id": str(expected_id),
        "email": "verified@example.com",
        "email_confirmed_at": "2026-01-01T00:00:00Z",
        "user_metadata": {"full_name": "Verified Citizen"},
    }
    requests: list[tuple[str, dict]] = []

    def fake_get(self, url, *, headers=None, **kwargs):
        requests.append((str(url), dict(headers or {})))
        return _AuthUserResponse(auth_payload)

    monkeypatch.setattr(httpx.Client, "get", fake_get)
    monkeypatch.setattr(jwks_client, "_fetch_jwks", lambda url: None)

    hs_token = jwt.encode(
        {"sub": str(uuid.uuid4()), "exp": 2_000_000_000},
        "legacy-project-secret",
        algorithm="HS256",
    )
    claims = verify_supabase_access_token(hs_token, test_settings)
    assert claims.supabase_user_id == expected_id
    assert claims.auth_user is not None and claims.auth_user.email_confirmed
    assert requests[-1][0] == "https://example.supabase.co/auth/v1/user"
    assert requests[-1][1]["Authorization"] == f"Bearer {hs_token}"
    assert requests[-1][1]["apikey"] == "test-secret-key"

    # Projects without a JWKS use the same Auth endpoint even for an asymmetric token.
    rs_token = mint_supabase_jwt(rsa_keys["priv1"], kid="test-kid-1")
    rs_claims = verify_supabase_access_token(rs_token, test_settings)
    assert rs_claims.supabase_user_id == expected_id


def test_missing_and_invalid_auth_rejected(client) -> None:
    test_client, _, _, _ = client
    assert test_client.get("/api/v1/auth/me").status_code == 401
    assert test_client.get("/api/v1/documents").status_code == 401
    assert test_client.get("/api/v1/assistant/conversations").status_code == 401
    assert test_client.get("/api/v1/auth/me", headers={"Authorization": "Bearer not-a-jwt"}).status_code == 401
    assert test_client.post("/api/v1/auth/login", json={}).status_code == 404
    assert test_client.post("/api/v1/auth/register", json={}).status_code == 404
    assert test_client.post("/api/v1/webhooks/clerk", json={}).status_code == 404


def test_auth_me_links_legacy_profile_only_after_auth_confirms_email(client, monkeypatch) -> None:
    test_client, session, rsa_keys, _ = client
    legacy = User(email="alice@example.com", supabase_user_id=None, role=UserRole.citizen)
    legacy.profile = UserProfile(display_name="Legacy Alice", preferred_language="ps")
    session.add(legacy)
    session.commit()

    subject = str(uuid.uuid4())
    monkeypatch.setattr(
        auth_dependencies,
        "fetch_supabase_auth_user",
        lambda token: SupabaseAuthUser(uuid.UUID(subject), "alice@example.com", True, {}),
    )
    token = mint_supabase_jwt(rsa_keys["priv1"], sub=subject, email="alice@example.com")
    res = test_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    body = res.json()
    assert body["id"] == str(legacy.id)
    assert body["supabase_user_id"] == subject
    assert body["preferred_language"] == "ps"
    assert body["display_name"] == "Legacy Alice"


def test_unconfirmed_auth_email_does_not_link_legacy_row(client, monkeypatch) -> None:
    test_client, session, rsa_keys, _ = client
    legacy = User(email="alice@example.com", supabase_user_id=None, role=UserRole.citizen)
    session.add(legacy)
    session.commit()
    subject = str(uuid.uuid4())
    monkeypatch.setattr(
        auth_dependencies,
        "fetch_supabase_auth_user",
        lambda token: SupabaseAuthUser(uuid.UUID(subject), "alice@example.com", False, {}),
    )
    token = mint_supabase_jwt(rsa_keys["priv1"], sub=subject, email="alice@example.com")
    response = test_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    assert response.json()["id"] != str(legacy.id)
    assert response.json()["email"] is None
    assert legacy.supabase_user_id is None


def test_role_guard_foundation(client) -> None:
    test_client, session, rsa_keys, _ = client

    @app.get("/api/v1/_test-admin-only")
    def _admin_only(user: User = Depends(require_roles(UserRole.admin, UserRole.super_admin))):
        return {"ok": True, "role": user.role.value}

    try:
        subject = str(uuid.uuid4())
        citizen_token = mint_supabase_jwt(rsa_keys["priv1"], sub=subject, email="cit@example.com")
        response = test_client.get(
            "/api/v1/_test-admin-only", headers={"Authorization": f"Bearer {citizen_token}"}
        )
        assert response.status_code == 403

        admin_user = session.query(User).filter(User.supabase_user_id == uuid.UUID(subject)).one()
        admin_user.role = UserRole.admin
        session.commit()
        response = test_client.get(
            "/api/v1/_test-admin-only", headers={"Authorization": f"Bearer {citizen_token}"}
        )
        assert response.status_code == 200
        assert response.json()["role"] == "admin"
    finally:
        app.router.routes = [r for r in app.router.routes if getattr(r, "path", "") != "/api/v1/_test-admin-only"]
