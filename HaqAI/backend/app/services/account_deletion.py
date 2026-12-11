import hashlib
import logging
import uuid
from urllib.parse import quote

import httpx

from app.config import Settings, get_settings

logger = logging.getLogger(__name__)


class AccountDeletionServiceError(RuntimeError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def supabase_user_id_hash(supabase_user_id: uuid.UUID) -> str:
    """Stable suppression key for tokens belonging to a deleted Auth identity."""
    return hashlib.sha256(str(supabase_user_id).encode("ascii")).hexdigest()


def deletion_status_token_hash(secret: str) -> str:
    return hashlib.sha256(secret.encode("ascii")).hexdigest()


def ensure_account_deletion_configured(settings: Settings | None = None) -> Settings:
    cfg = settings or get_settings()
    if not cfg.supabase_url.strip() or not cfg.supabase_secret_key.strip():
        raise AccountDeletionServiceError("supabase_not_configured")
    return cfg


def delete_supabase_auth_user(
    supabase_user_id: uuid.UUID,
    settings: Settings | None = None,
) -> None:
    """Permanently delete an Auth user through the backend-only Admin API."""
    cfg = ensure_account_deletion_configured(settings)
    issuer = cfg.supabase_auth_issuer.rstrip("/")
    secret = cfg.supabase_secret_key.strip()
    try:
        with httpx.Client(timeout=20.0, follow_redirects=False) as client:
            response = client.delete(
                f"{issuer}/admin/users/{quote(str(supabase_user_id), safe='')}",
                headers={
                    "Authorization": f"Bearer {secret}",
                    "apikey": secret,
                },
            )
    except httpx.HTTPError as exc:
        logger.warning("Supabase Auth account deletion HTTP error: %s", type(exc).__name__)
        raise AccountDeletionServiceError("auth_service_unavailable") from exc

    if response.status_code in (200, 204, 404):
        return
    if response.status_code >= 500:
        raise AccountDeletionServiceError("auth_service_unavailable")
    logger.warning("Supabase Auth account deletion returned status %s", response.status_code)
    raise AccountDeletionServiceError("auth_deletion_failed")
