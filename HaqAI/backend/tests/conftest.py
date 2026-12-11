import base64
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
import jwt
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings, get_settings
from app.database import Base, get_db
from app.main import app
from app.security import jwks_client
from app.services.rate_limit import rate_limiter


def _b64url_uint(val: int) -> str:
    raw = val.to_bytes((val.bit_length() + 7) // 8, "big")
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def generate_rsa_jwk_pair(kid: str = "test-kid-1") -> tuple[Any, dict[str, Any]]:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pub_numbers = private_key.public_key().public_numbers()
    jwk = {
        "kty": "RSA",
        "use": "sig",
        "alg": "RS256",
        "kid": kid,
        "n": _b64url_uint(pub_numbers.n),
        "e": _b64url_uint(pub_numbers.e),
    }
    return private_key, jwk


def mint_clerk_jwt(
    private_key: Any,
    *,
    kid: str = "test-kid-1",
    sub: str = "user_clerk_alice",
    issuer: str = "https://clerk.dastak.test",
    audience: str | None = "dastak-api",
    email: str | None = "alice@example.com",
    name: str | None = "Alice Citizen",
    expires_delta: timedelta = timedelta(minutes=15),
) -> str:
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "sub": sub,
        "iss": issuer,
        "iat": int(now.timestamp()),
        "nbf": int((now - timedelta(seconds=5)).timestamp()),
        "exp": int((now + expires_delta).timestamp()),
        "sid": "sess_test_123",
    }
    if audience:
        payload["aud"] = audience
    if email:
        payload["email"] = email
    if name:
        payload["name"] = name
    return jwt.encode(payload, private_key, algorithm="RS256", headers={"kid": kid})


@pytest.fixture()
def test_db_session(tmp_path: Path):
    db_file = tmp_path / "test_dastak.db"
    url = f"sqlite:///{db_file}"
    engine = create_engine(url, connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = TestingSessionLocal()
    try:
        yield session, engine, url
    finally:
        session.close()
        engine.dispose()


@pytest.fixture()
def rsa_keys():
    priv1, jwk1 = generate_rsa_jwk_pair("test-kid-1")
    priv2, jwk2 = generate_rsa_jwk_pair("test-kid-2")
    return {"priv1": priv1, "jwk1": jwk1, "priv2": priv2, "jwk2": jwk2}


@pytest.fixture()
def test_settings(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Settings:
    jwks_client.clear_cache()
    rate_limiter.reset_for_tests()
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'settings.db'}")
    monkeypatch.setenv("CLERK_ISSUER", "https://clerk.dastak.test")
    monkeypatch.setenv("CLERK_AUDIENCE", "dastak-api")
    monkeypatch.setenv("CLERK_WEBHOOK_SECRET", "whsec_" + base64.b64encode(b"dastak_test_webhook_secret_32byt").decode())
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "test-service-role-key")
    monkeypatch.setenv("SUPABASE_STORAGE_BUCKET", "citizen-documents")
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test-key")
    monkeypatch.setenv("OPENROUTER_MODEL", "openai/gpt-4o-mini")
    monkeypatch.setenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")
    monkeypatch.setenv("REDIS_URL", "")
    get_settings.cache_clear()
    cfg = get_settings()
    yield cfg
    get_settings.cache_clear()
    jwks_client.clear_cache()
    rate_limiter.reset_for_tests()


@pytest.fixture()
def client(
    test_db_session,
    test_settings: Settings,
    rsa_keys,
    monkeypatch: pytest.MonkeyPatch,
):
    session, _, _ = test_db_session

    def _override_get_db():
        try:
            yield session
        finally:
            pass

    monkeypatch.setattr(
        jwks_client,
        "_fetch_jwks",
        lambda url: {"test-kid-1": rsa_keys["jwk1"]},
    )

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as c:
        yield c, session, rsa_keys, test_settings
    app.dependency_overrides.clear()
