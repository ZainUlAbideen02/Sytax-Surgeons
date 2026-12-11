from dataclasses import dataclass
import logging
import threading
import time
from typing import Any
import uuid

import httpx
import jwt
from jwt import InvalidTokenError, PyJWK, PyJWTError

from app.config import Settings, get_settings

logger = logging.getLogger(__name__)

ASYMMETRIC_ALGORITHMS = frozenset({"RS256", "RS384", "RS512", "ES256", "ES384", "ES512", "EdDSA"})


class SupabaseAuthError(Exception):
    """Raised when a Supabase access token is invalid or auth is misconfigured."""


class SupabaseAuthUnavailable(SupabaseAuthError):
    """Raised when Supabase Auth cannot be reached to verify a token."""


class SupabaseJWKSUnavailable(SupabaseAuthError):
    """Raised when this Supabase project does not publish an asymmetric JWKS."""


@dataclass(frozen=True)
class SupabaseAuthUser:
    id: uuid.UUID
    email: str | None
    email_confirmed: bool
    user_metadata: dict[str, Any]


@dataclass(frozen=True)
class VerifiedSupabaseClaims:
    supabase_user_id: uuid.UUID
    email: str | None = None
    display_name: str | None = None
    avatar_url: str | None = None
    auth_user: SupabaseAuthUser | None = None


class SupabaseJWKSClient:
    """Thread-safe Supabase JWKS cache with one refresh on signing-key rotation."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._keys_by_kid: dict[str, dict[str, Any]] = {}
        self._fetched_at = 0.0
        self._cached_url = ""
        self._has_jwks = True

    def clear_cache(self) -> None:
        with self._lock:
            self._keys_by_kid = {}
            self._fetched_at = 0.0
            self._cached_url = ""
            self._has_jwks = True

    @staticmethod
    def _fetch_jwks(jwks_url: str) -> dict[str, dict[str, Any]] | None:
        try:
            with httpx.Client(timeout=10.0, follow_redirects=False) as client:
                response = client.get(jwks_url)
        except httpx.HTTPError as exc:
            logger.warning("Failed to fetch Supabase JWKS: %s", type(exc).__name__)
            raise SupabaseAuthUnavailable("Unable to reach Supabase Auth") from exc

        if response.status_code == 404:
            return None
        if response.status_code >= 500:
            raise SupabaseAuthUnavailable("Supabase Auth is temporarily unavailable")
        if response.status_code != 200:
            raise SupabaseAuthError("Unable to load Supabase signing keys")

        try:
            payload = response.json()
        except ValueError as exc:
            raise SupabaseAuthUnavailable("Supabase returned an invalid JWKS response") from exc
        keys = payload.get("keys") if isinstance(payload, dict) else None
        if not isinstance(keys, list):
            raise SupabaseAuthUnavailable("Supabase returned an invalid JWKS response")
        if not keys:
            return None
        return {key["kid"]: key for key in keys if isinstance(key, dict) and isinstance(key.get("kid"), str)}

    def get_signing_key(self, jwks_url: str, kid: str, ttl_seconds: int, algorithm: str) -> Any:
        now = time.monotonic()
        cache_ttl = min(max(ttl_seconds, 0), 600)
        with self._lock:
            cache_valid = (
                self._cached_url == jwks_url
                and (now - self._fetched_at) < cache_ttl
            )
            if not cache_valid:
                keys = self._fetch_jwks(jwks_url)
                self._keys_by_kid = keys or {}
                self._has_jwks = keys is not None
                self._fetched_at = time.monotonic()
                self._cached_url = jwks_url

            if not self._has_jwks:
                raise SupabaseJWKSUnavailable("This Supabase project does not publish asymmetric signing keys")

            jwk_dict = self._keys_by_kid.get(kid)
            if not jwk_dict:
                # Supabase signing-key rotation can precede the configured cache TTL.
                keys = self._fetch_jwks(jwks_url)
                self._keys_by_kid = keys or {}
                self._has_jwks = keys is not None
                self._fetched_at = time.monotonic()
                if not self._has_jwks:
                    raise SupabaseJWKSUnavailable("This Supabase project does not publish asymmetric signing keys")
                jwk_dict = self._keys_by_kid.get(kid)

        if not jwk_dict:
            raise SupabaseAuthError("Unknown Supabase signing key")
        if jwk_dict.get("use") not in (None, "sig"):
            raise SupabaseAuthError("Supabase JWKS key is not a signing key")
        key_ops = jwk_dict.get("key_ops")
        if isinstance(key_ops, list) and "verify" not in key_ops:
            raise SupabaseAuthError("Supabase JWKS key cannot verify signatures")
        declared_algorithm = jwk_dict.get("alg")
        if declared_algorithm and declared_algorithm != algorithm:
            raise SupabaseAuthError("Supabase signing key algorithm does not match the token")
        try:
            return PyJWK.from_dict(jwk_dict, algorithm=algorithm).key
        except (PyJWTError, ValueError, TypeError) as exc:
            raise SupabaseAuthError("Invalid Supabase signing key") from exc


jwks_client = SupabaseJWKSClient()


def _auth_user_from_response(payload: Any) -> SupabaseAuthUser:
    if not isinstance(payload, dict):
        raise SupabaseAuthUnavailable("Supabase returned an invalid user response")
    try:
        auth_user_id = uuid.UUID(str(payload.get("id", "")))
    except (ValueError, TypeError, AttributeError) as exc:
        raise SupabaseAuthUnavailable("Supabase returned an invalid user identity") from exc

    email = payload.get("email")
    if not isinstance(email, str) or not email.strip():
        email = None
    user_metadata = payload.get("user_metadata")
    if not isinstance(user_metadata, dict):
        user_metadata = {}
    return SupabaseAuthUser(
        id=auth_user_id,
        email=email.strip().lower() if email else None,
        email_confirmed=bool(payload.get("email_confirmed_at")),
        user_metadata=user_metadata,
    )


def fetch_supabase_auth_user(token: str, settings: Settings | None = None) -> SupabaseAuthUser:
    cfg = settings or get_settings()
    if not cfg.supabase_url.strip() or not cfg.supabase_secret_key.strip():
        raise SupabaseAuthUnavailable("Supabase Auth verification is not configured")
    endpoint = f"{cfg.supabase_auth_issuer}/user"
    try:
        with httpx.Client(timeout=10.0, follow_redirects=False) as client:
            response = client.get(
                endpoint,
                headers={
                    "Authorization": f"Bearer {token}",
                    "apikey": cfg.supabase_secret_key.strip(),
                },
            )
    except httpx.HTTPError as exc:
        logger.warning("Supabase Auth user verification failed: %s", type(exc).__name__)
        raise SupabaseAuthUnavailable("Unable to reach Supabase Auth") from exc

    if response.status_code in (401, 403):
        raise SupabaseAuthError("Invalid or expired Supabase access token")
    if response.status_code >= 500:
        raise SupabaseAuthUnavailable("Supabase Auth is temporarily unavailable")
    if response.status_code != 200:
        raise SupabaseAuthError("Supabase Auth could not verify the access token")
    try:
        return _auth_user_from_response(response.json())
    except ValueError as exc:
        raise SupabaseAuthUnavailable("Supabase returned an invalid user response") from exc


def _display_name(metadata: dict[str, Any]) -> str | None:
    for name in ("display_name", "full_name", "name"):
        value = metadata.get(name)
        if isinstance(value, str) and value.strip():
            return value.strip()[:120]
    return None


def _avatar_url(metadata: dict[str, Any]) -> str | None:
    for name in ("avatar_url", "picture"):
        value = metadata.get(name)
        if isinstance(value, str) and value.strip():
            return value.strip()[:500]
    return None


def verify_supabase_access_token(token: str, settings: Settings | None = None) -> VerifiedSupabaseClaims:
    cfg = settings or get_settings()
    if not cfg.supabase_url.strip():
        raise SupabaseAuthUnavailable("Supabase Auth verification is not configured")
    try:
        header = jwt.get_unverified_header(token)
    except InvalidTokenError as exc:
        raise SupabaseAuthError("Malformed authentication token") from exc

    algorithm = header.get("alg")
    if algorithm == "HS256":
        auth_user = fetch_supabase_auth_user(token, cfg)
        metadata = auth_user.user_metadata
        return VerifiedSupabaseClaims(
            supabase_user_id=auth_user.id,
            email=auth_user.email,
            display_name=_display_name(metadata),
            avatar_url=_avatar_url(metadata),
            auth_user=auth_user,
        )

    if algorithm not in ASYMMETRIC_ALGORITHMS:
        raise SupabaseAuthError("Unsupported Supabase signing algorithm")
    kid = header.get("kid")
    if not isinstance(kid, str) or not kid.strip():
        raise SupabaseAuthError("Supabase access token is missing its signing key identifier")
    jwks_url = cfg.supabase_jwks_url
    if not jwks_url:
        raise SupabaseAuthError("Supabase Auth is not configured")

    try:
        signing_key = jwks_client.get_signing_key(
            jwks_url, kid, cfg.supabase_jwks_cache_ttl_seconds, algorithm
        )
    except SupabaseJWKSUnavailable:
        # Older Supabase projects using HS256 expose no JWKS. The Auth user endpoint
        # validates the bearer token server-side and returns the authoritative ID.
        auth_user = fetch_supabase_auth_user(token, cfg)
        metadata = auth_user.user_metadata
        return VerifiedSupabaseClaims(
            supabase_user_id=auth_user.id,
            email=auth_user.email,
            display_name=_display_name(metadata),
            avatar_url=_avatar_url(metadata),
            auth_user=auth_user,
        )

    try:
        payload = jwt.decode(
            token,
            signing_key,
            algorithms=[algorithm],
            audience="authenticated",
            issuer=cfg.supabase_auth_issuer,
            options={"require": ["sub", "exp", "iss", "aud"]},
            leeway=0,
        )
    except InvalidTokenError as exc:
        raise SupabaseAuthError("Invalid or expired Supabase access token") from exc

    try:
        subject = uuid.UUID(str(payload.get("sub", "")))
    except (ValueError, TypeError, AttributeError) as exc:
        raise SupabaseAuthError("Supabase access token has an invalid subject") from exc

    email = payload.get("email")
    if not isinstance(email, str) or not email.strip():
        email = None
    metadata = payload.get("user_metadata")
    if not isinstance(metadata, dict):
        metadata = {}
    return VerifiedSupabaseClaims(
        supabase_user_id=subject,
        email=email.strip().lower() if email else None,
        display_name=_display_name(metadata),
        avatar_url=_avatar_url(metadata),
    )
