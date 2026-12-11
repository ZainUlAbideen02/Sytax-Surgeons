from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Dastak API"
    app_env: str = "development"
    frontend_url: str = "http://localhost:3000"
    backend_url: str = "http://localhost:8000"
    backend_cors_origins: str = "http://localhost:3000"

    # Database (Supabase PostgreSQL in staging/production; sqlite allowed for unit tests)
    database_url: str = "sqlite:///./dastak.db"
    db_pool_size: int = 5
    db_max_overflow: int = 10
    db_pool_recycle: int = 1800
    db_use_null_pool: bool = False

    # Redis (rate limiting and quotas)
    redis_url: str = "redis://localhost:6379/0"

    # Clerk Authentication
    clerk_issuer: str = ""
    clerk_jwks_url: str = ""
    clerk_audience: str = ""
    clerk_secret_key: str = ""
    clerk_webhook_secret: str = ""
    clerk_jwks_cache_ttl_seconds: int = 3600

    # Supabase Storage (Backend only; never expose service-role key to browser)
    supabase_url: str = ""
    supabase_service_role_key: str = ""
    supabase_storage_bucket: str = "citizen-documents"
    supabase_signed_url_ttl_seconds: int = 300

    # Document Upload & OCR
    max_upload_size_mb: int = 10
    max_pdf_pages: int = 15
    tesseract_cmd: str = ""
    ocr_primary_engine: str = "paddleocr"
    ocr_low_confidence_threshold: float = 0.60
    document_retention_days: int = 90

    # OpenRouter AI
    openrouter_api_key: str = ""
    openrouter_model: str = "openai/gpt-4o-mini"
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_app_name: str = "Dastak"
    openrouter_timeout_seconds: float = 45.0
    openrouter_max_retries: int = 2

    # Security, Rate Limits & AI Quotas
    rate_limit_requests_per_minute: int = 60
    ai_daily_request_limit: int = 30
    upload_daily_limit: int = 20

    model_config = SettingsConfigDict(env_file=".env", case_sensitive=False, extra="ignore")

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.backend_cors_origins.split(",") if origin.strip()]

    @property
    def resolved_clerk_jwks_url(self) -> str:
        if self.clerk_jwks_url.strip():
            return self.clerk_jwks_url.strip()
        if self.clerk_issuer.strip():
            return f"{self.clerk_issuer.strip().rstrip('/')}/.well-known/jwks.json"
        return ""

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    return Settings()
