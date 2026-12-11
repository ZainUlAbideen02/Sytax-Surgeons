import base64
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import uuid

from alembic import command
from alembic.config import Config
from fastapi import Depends
from sqlalchemy import create_engine, inspect, text
from svix.webhooks import Webhook

from app.dependencies import require_roles
from app.main import app
from app.models import User, UserLocation, UserProfile, UserRole
from app.security import ClerkAuthError, jwks_client, verify_clerk_jwt
from tests.conftest import mint_clerk_jwt


def test_alembic_upgrade_preserves_phase1_records(tmp_path: Path, monkeypatch) -> None:
    db_file = tmp_path / "migration_test.db"
    db_url = f"sqlite:///{db_file}"
    monkeypatch.setenv("DATABASE_URL", db_url)

    backend_dir = Path(__file__).resolve().parents[1]
    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_dir / "migrations"))
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)

    # 1. Run Phase 1 migration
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

    # 2. Upgrade to Phase 2
    command.upgrade(alembic_cfg, "head")

    inspector = inspect(engine)
    user_cols = {col["name"] for col in inspector.get_columns("users")}
    assert "clerk_user_id" in user_cols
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
            text("SELECT email, clerk_user_id FROM users WHERE id = :id"),
            {"id": legacy_user_id},
        ).first()
        assert preserved_user is not None
        assert preserved_user[0] == "phase1@example.com"
        assert preserved_user[1] is None

        preserved_loc = conn.execute(
            text("SELECT location_id FROM user_locations WHERE user_id = :uid"),
            {"uid": legacy_user_id},
        ).first()
        assert preserved_loc is not None

    engine.dispose()


def test_clerk_jwt_validation_and_rotation(test_settings, rsa_keys, monkeypatch) -> None:
    keys = {"test-kid-1": rsa_keys["jwk1"]}
    monkeypatch.setattr(jwks_client, "_fetch_jwks", lambda url: dict(keys))

    token = mint_clerk_jwt(rsa_keys["priv1"], kid="test-kid-1")
    claims = verify_clerk_jwt(token, test_settings)
    assert claims.clerk_user_id == "user_clerk_alice"
    assert claims.email == "alice@example.com"

    # Key rotation: rotate JWKS to kid-2 without clearing cache manually
    keys["test-kid-2"] = rsa_keys["jwk2"]
    rotated_token = mint_clerk_jwt(rsa_keys["priv2"], kid="test-kid-2", sub="user_clerk_rotated")
    rotated_claims = verify_clerk_jwt(rotated_token, test_settings)
    assert rotated_claims.clerk_user_id == "user_clerk_rotated"

    # Expired token rejected
    expired_token = mint_clerk_jwt(
        rsa_keys["priv1"], kid="test-kid-1", expires_delta=timedelta(minutes=-5)
    )
    try:
        verify_clerk_jwt(expired_token, test_settings)
        assert False, "Expected expired token to fail"
    except ClerkAuthError:
        pass

    # Wrong issuer rejected
    wrong_iss = mint_clerk_jwt(rsa_keys["priv1"], kid="test-kid-1", issuer="https://evil.example")
    try:
        verify_clerk_jwt(wrong_iss, test_settings)
        assert False, "Expected wrong issuer to fail"
    except ClerkAuthError:
        pass

    # Wrong audience rejected
    wrong_aud = mint_clerk_jwt(rsa_keys["priv1"], kid="test-kid-1", audience="other-app")
    try:
        verify_clerk_jwt(wrong_aud, test_settings)
        assert False, "Expected wrong audience to fail"
    except ClerkAuthError:
        pass


def test_missing_and_invalid_auth_rejected(client) -> None:
    test_client, _, _, _ = client
    assert test_client.get("/api/v1/auth/me").status_code == 401
    assert test_client.get("/api/v1/documents").status_code == 401
    assert test_client.get("/api/v1/assistant/conversations").status_code == 401
    assert (
        test_client.get(
            "/api/v1/auth/me", headers={"Authorization": "Bearer not-a-jwt"}
        ).status_code
        == 401
    )
    # Legacy password endpoints must no longer exist
    assert test_client.post("/api/v1/auth/login", json={}).status_code == 404
    assert test_client.post("/api/v1/auth/register", json={}).status_code == 404


def test_auth_me_syncs_and_links_phase1_profile(client) -> None:
    test_client, session, rsa_keys, _ = client

    # Seed pre-existing Phase 1 user with profile
    legacy = User(email="alice@example.com", clerk_user_id=None, role=UserRole.citizen)
    legacy.profile = UserProfile(display_name="Legacy Alice", preferred_language="ps")
    session.add(legacy)
    session.commit()

    token = mint_clerk_jwt(
        rsa_keys["priv1"], sub="user_clerk_alice", email="alice@example.com"
    )
    res = test_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    body = res.json()
    assert body["id"] == str(legacy.id)
    assert body["clerk_user_id"] == "user_clerk_alice"
    assert body["preferred_language"] == "ps"
    assert body["display_name"] == "Legacy Alice"


def test_clerk_webhook_svix_verification_and_idempotency(client) -> None:
    test_client, session, _, settings = client
    secret = settings.clerk_webhook_secret
    wh = Webhook(secret)

    payload_obj = {
        "type": "user.created",
        "data": {
            "id": "user_webhook_1",
            "primary_email_address_id": "email_1",
            "email_addresses": [{"id": "email_1", "email_address": "citizen@example.pk"}],
            "first_name": "Sara",
            "last_name": "Khan",
            "image_url": "https://img.clerk.test/avatar.png",
            "public_metadata": {"role": "citizen"},
        },
    }
    payload_str = json.dumps(payload_obj)
    now_dt = datetime.now(timezone.utc)
    ts = int(now_dt.timestamp())
    msg_id = "msg_test_1"
    sig = wh.sign(msg_id, now_dt, payload_str)
    headers = {
        "svix-id": msg_id,
        "svix-timestamp": str(ts),
        "svix-signature": sig,
        "Content-Type": "application/json",
    }

    res1 = test_client.post("/api/v1/webhooks/clerk", content=payload_str, headers=headers)
    assert res1.status_code == 200
    assert res1.json()["status"] == "processed"

    # Repeat webhook must be idempotent
    res2 = test_client.post("/api/v1/webhooks/clerk", content=payload_str, headers=headers)
    assert res2.status_code == 200
    assert session.query(User).filter(User.clerk_user_id == "user_webhook_1").count() == 1

    # Invalid signature rejected
    bad_headers = dict(headers)
    bad_headers["svix-signature"] = "v1,invalidsignature"
    res_bad = test_client.post("/api/v1/webhooks/clerk", content=payload_str, headers=bad_headers)
    assert res_bad.status_code == 400


def test_role_guard_foundation(client) -> None:
    test_client, session, rsa_keys, _ = client

    @app.get("/api/v1/_test-admin-only")
    def _admin_only(user: User = Depends(require_roles(UserRole.admin, UserRole.super_admin))):
        return {"ok": True, "role": user.role.value}

    try:
        citizen_token = mint_clerk_jwt(
            rsa_keys["priv1"], sub="user_citizen_role", email="cit@example.com"
        )
        r_cit = test_client.get(
            "/api/v1/_test-admin-only", headers={"Authorization": f"Bearer {citizen_token}"}
        )
        assert r_cit.status_code == 403

        admin_user = session.query(User).filter(User.clerk_user_id == "user_citizen_role").one()
        admin_user.role = UserRole.admin
        session.commit()

        r_adm = test_client.get(
            "/api/v1/_test-admin-only", headers={"Authorization": f"Bearer {citizen_token}"}
        )
        assert r_adm.status_code == 200
        assert r_adm.json()["role"] == "admin"
    finally:
        app.router.routes = [r for r in app.router.routes if getattr(r, "path", "") != "/api/v1/_test-admin-only"]
