import os

import pytest
from sqlalchemy import create_engine, text

from app.config import Settings
from app.services.openrouter import analyze_with_openrouter
from app.services.storage import SupabaseStorageService, generate_storage_path


@pytest.mark.integration
def test_real_supabase_postgres_connectivity() -> None:
    db_url = os.getenv("TEST_INTEGRATION_DATABASE_URL", "").strip()
    if not db_url:
        pytest.skip("TEST_INTEGRATION_DATABASE_URL is not configured.")
    engine = create_engine(db_url, pool_pre_ping=True)
    with engine.connect() as conn:
        val = conn.execute(text("SELECT 1")).scalar()
        assert val == 1
    engine.dispose()


@pytest.mark.integration
def test_real_supabase_private_storage_roundtrip() -> None:
    supabase_url = os.getenv("SUPABASE_URL", "").strip()
    service_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    if not supabase_url or not service_key or "example.supabase.co" in supabase_url:
        pytest.skip("Real SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY are not configured.")

    import uuid

    cfg = Settings(
        supabase_url=supabase_url,
        supabase_service_role_key=service_key,
        supabase_storage_bucket=os.getenv("SUPABASE_STORAGE_BUCKET", "citizen-documents"),
    )
    storage = SupabaseStorageService(cfg)
    storage.ensure_private_bucket()
    path = generate_storage_path(uuid.uuid4(), "txt")
    storage.upload_bytes(path, b"dastak-integration-check", "text/plain")
    try:
        downloaded = storage.download_bytes(path)
        assert downloaded == b"dastak-integration-check"
        signed = storage.create_signed_url(path, 60)
        assert signed.startswith("http")
    finally:
        storage.delete_object(path)


@pytest.mark.integration
def test_real_openrouter_structured_response() -> None:
    api_key = os.getenv("OPENROUTER_API_KEY", "").strip()
    if not api_key or api_key.startswith("sk-or-test"):
        pytest.skip("Real OPENROUTER_API_KEY is not configured.")

    cfg = Settings(
        openrouter_api_key=api_key,
        openrouter_model=os.getenv("OPENROUTER_MODEL", "openai/gpt-4o-mini"),
    )
    result = analyze_with_openrouter(
        question="What does a Benazir Income Support Programme 8171 SMS mean?",
        document_text=None,
        preferred_language="en",
        settings=cfg,
    )
    assert result.structured.summary
    assert result.structured.what_it_means
