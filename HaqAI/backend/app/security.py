from dataclasses import dataclass
import logging
import threading
import time
from typing import Any

import httpx
import jwt
from jwt import InvalidTokenError, PyJWK
from svix.webhooks import Webhook, WebhookVerificationError

from app.config import Settings, get_settings

logger = logging.getLogger(__name__)


class ClerkAuthError(Exception):
    """Raised when a Clerk JWT or webhook signature is invalid or unconfigured."""


@dataclass
class VerifiedClerkClaims:
    clerk_user_id: str
    email: str | None = None
    display_name: str | None = None
    avatar_url: str | None = None
    session_id: str | None = None


class ClerkJWKSClient:
    """Thread-safe JWKS cache with key-rotation refresh for Clerk RS256 tokens."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._keys_by_kid: dict[str, dict[str, Any]] = {}
        self._fetched_at: float = 0.0
        self._cached_url: str = ""

    def clear_cache(self) -> None:
        with self._lock:
            self._keys_by_kid = {}
            self._fetched_at = 0.0
            self._cached_url = ""

    def _fetch_jwks(self, jwks_url: str) -> dict[str, dict[str, Any]]:
        try:
            with httpx.Client(timeout=10.0) as client:
                response = client.get(jwks_url)
                response.raise_for_status()
                payload = response.json()
        except httpx.HTTPError as exc:
            logger.warning("Failed to fetch Clerk JWKS: %s", type(exc).__name__)
            raise ClerkAuthError("Unable to reach authentication key server") from exc

        keys = payload.get("keys")
        if not isinstance(keys, list):
            raise ClerkAuthError("Invalid JWKS response format")
        return {k["kid"]: k for k in keys if isinstance(k, dict) and k.get("kid")}

    def get_signing_key(self, jwks_url: str, kid: str, ttl_seconds: int) -> Any:
        now = time.monotonic()
        with self._lock:
            cache_valid = (
                self._cached_url == jwks_url
                and bool(self._keys_by_kid)
                and (now - self._fetched_at) < ttl_seconds
            )
            if not cache_valid:
                self._keys_by_kid = self._fetch_jwks(jwks_url)
                self._fetched_at = time.monotonic()
                self._cached_url = jwks_url

            jwk_dict = self._keys_by_kid.get(kid)
            if not jwk_dict:
                # Key rotation: refresh once if kid is missing from cached JWKS
                self._keys_by_kid = self._fetch_jwks(jwks_url)
                self._fetched_at = time.monotonic()
                self._cached_url = jwks_url
                jwk_dict = self._keys_by_kid.get(kid)

        if not jwk_dict:
            raise ClerkAuthError("Unknown signing key")

        return PyJWK.from_dict(jwk_dict).key


jwks_client = ClerkJWKSClient()


def verify_clerk_jwt(token: str, settings: Settings | None = None) -> VerifiedClerkClaims:
    cfg = settings or get_settings()
    jwks_url = cfg.resolved_clerk_jwks_url
    if not jwks_url:
        raise ClerkAuthError("Clerk JWKS/Issuer is not configured on the backend")

    try:
        header = jwt.get_unverified_header(token)
    except InvalidTokenError as exc:
        raise ClerkAuthError("Malformed authentication token") from exc

    kid = header.get("kid")
    if not kid or not isinstance(kid, str):
        raise ClerkAuthError("Token missing key identifier")

    signing_key = jwks_client.get_signing_key(jwks_url, kid, cfg.clerk_jwks_cache_ttl_seconds)

    decode_options: dict[str, Any] = {
        "require": ["sub", "exp"],
        "verify_signature": True,
        "verify_exp": True,
        "verify_nbf": True,
        "verify_iss": bool(cfg.clerk_issuer.strip()),
        "verify_aud": bool(cfg.clerk_audience.strip()),
    }
    decode_kwargs: dict[str, Any] = {
        "algorithms": ["RS256"],
        "options": decode_options,
        "leeway": 10,
    }
    if cfg.clerk_issuer.strip():
        decode_kwargs["issuer"] = cfg.clerk_issuer.strip().rstrip("/")
    if cfg.clerk_audience.strip():
        decode_kwargs["audience"] = cfg.clerk_audience.strip()

    try:
        payload = jwt.decode(token, signing_key, **decode_kwargs)
    except InvalidTokenError as exc:
        raise ClerkAuthError("Invalid or expired authentication token") from exc

    subject = payload.get("sub")
    if not subject or not isinstance(subject, str):
        raise ClerkAuthError("Token missing subject")

    email = payload.get("email")
    if not isinstance(email, str) or not email.strip():
        email = None

    name = payload.get("name") or payload.get("full_name")
    if not isinstance(name, str) or not name.strip():
        name = None

    avatar = payload.get("image_url") or payload.get("picture")
    if not isinstance(avatar, str) or not avatar.strip():
        avatar = None

    sid = payload.get("sid")
    return VerifiedClerkClaims(
        clerk_user_id=subject.strip(),
        email=email.strip().lower() if email else None,
        display_name=name.strip() if name else None,
        avatar_url=avatar.strip() if avatar else None,
        session_id=sid if isinstance(sid, str) else None,
    )


def verify_clerk_webhook_signature(
    payload_bytes: bytes,
    headers: dict[str, str],
    webhook_secret: str | None = None,
) -> dict[str, Any]:
    secret = (webhook_secret or get_settings().clerk_webhook_secret).strip()
    if not secret:
        raise ClerkAuthError("Clerk webhook secret is not configured")

    normalized_headers = {k.lower(): v for k, v in headers.items()}
    required = ("svix-id", "svix-timestamp", "svix-signature")
    if not all(k in normalized_headers for k in required):
        raise ClerkAuthError("Missing required webhook signature headers")

    try:
        wh = Webhook(secret)
        verified = wh.verify(payload_bytes, normalized_headers)
        if not isinstance(verified, dict):
            raise ClerkAuthError("Invalid webhook payload")
        return verified
    except WebhookVerificationError as exc:
        raise ClerkAuthError("Invalid webhook signature") from exc
