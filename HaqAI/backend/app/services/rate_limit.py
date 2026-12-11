from collections import defaultdict
from datetime import datetime, timezone
import logging
import threading
import time

from fastapi import HTTPException, status
import redis

from app.config import get_settings

logger = logging.getLogger(__name__)


class RateLimiter:
    """Redis-backed fixed-window rate limiter with safe in-memory fallback."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._memory_counts: dict[str, tuple[int, float]] = defaultdict(lambda: (0, 0.0))
        self._redis_client: redis.Redis | None = None
        self._redis_checked = False

    def _get_redis(self) -> redis.Redis | None:
        if self._redis_checked:
            return self._redis_client
        self._redis_checked = True
        settings = get_settings()
        if not settings.redis_url.strip():
            return None
        try:
            client = redis.Redis.from_url(
                settings.redis_url.strip(),
                socket_connect_timeout=1.0,
                socket_timeout=1.0,
                decode_responses=True,
            )
            client.ping()
            self._redis_client = client
        except Exception:  # noqa: BLE001
            logger.info("Redis unavailable; using in-memory rate limit fallback")
            self._redis_client = None
        return self._redis_client

    def reset_for_tests(self) -> None:
        with self._lock:
            self._memory_counts.clear()

    def check_and_increment(self, key: str, limit: int, window_seconds: int) -> tuple[bool, int]:
        if limit <= 0:
            return True, 0

        client = self._get_redis()
        if client is not None:
            try:
                pipe = client.pipeline()
                pipe.incr(key)
                pipe.expire(key, window_seconds, nx=True)
                count, _ = pipe.execute()
                return int(count) <= limit, int(count)
            except Exception:  # noqa: BLE001
                pass

        now = time.monotonic()
        with self._lock:
            count, expires_at = self._memory_counts[key]
            if now >= expires_at:
                count = 0
                expires_at = now + window_seconds
            count += 1
            self._memory_counts[key] = (count, expires_at)
            return count <= limit, count


rate_limiter = RateLimiter()


def enforce_rate_limit(scope: str, subject_id: str, limit: int, window_seconds: int = 60) -> None:
    key = f"dastak:rl:{scope}:{subject_id}"
    allowed, _ = rate_limiter.check_and_increment(key, limit=limit, window_seconds=window_seconds)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many requests. Please wait a moment and try again.",
        )


def enforce_daily_quota(scope: str, subject_id: str, limit: int) -> None:
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    key = f"dastak:quota:{scope}:{today}:{subject_id}"
    allowed, _ = rate_limiter.check_and_increment(key, limit=limit, window_seconds=86400)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Daily {scope} limit reached. Please try again tomorrow.",
        )
