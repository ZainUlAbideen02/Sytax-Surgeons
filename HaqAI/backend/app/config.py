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

    # Supabase Authentication
    supabase_jwks_cache_ttl_seconds: int = 600

    # Supabase Auth and Storage (backend secret key; never expose it to the browser)
    supabase_url: str = ""
    supabase_secret_key: str = ""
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

    # Tavily research
    tavily_api_key: str = ""

    # Local Piper TTS. Voice files are installed in the backend image and are not
    # downloaded during user requests.
    piper_enabled: bool = False
    piper_executable_path: str = ""
    piper_voice_dir: str = "./models/piper"
    piper_cache_dir: str = "/tmp/dastak-piper-cache"
    piper_urdu_voice: str = "ur_PK-fasih-medium"
    piper_urdu_alternate_voice: str = "ur_PK-aegis_female-medium"
    piper_english_voice: str = "en_US-lessac-medium"
    piper_default_language: str = "ur"
    piper_max_chars: int = 50000
    piper_timeout_seconds: float = 180.0

    # Security, Rate Limits & AI Quotas
    rate_limit_requests_per_minute: int = 60
    ai_daily_request_limit: int = 30
    upload_daily_limit: int = 20

    model_config = SettingsConfigDict(env_file=".env", case_sensitive=False, extra="ignore")

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.backend_cors_origins.split(",") if origin.strip()]

    @property
    def supabase_auth_issuer(self) -> str:
        return f"{self.supabase_url.strip().rstrip('/')}/auth/v1" if self.supabase_url.strip() else ""

    @property
    def supabase_jwks_url(self) -> str:
        issuer = self.supabase_auth_issuer
        return f"{issuer}/.well-known/jwks.json" if issuer else ""

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    return Settings()
