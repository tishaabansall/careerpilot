"""Redis cache client with graceful in-memory TTL fallback and rate limiting."""

import json
import time
from typing import Any, Optional

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class CacheService:
    """Caches serialized JSON payloads in Redis or in-memory fallback."""

    def __init__(self) -> None:
        self._memory_store: dict[str, tuple[float, str]] = {}
        self._rate_store: dict[str, list[float]] = {}
        self._redis: Any = None
        self._redis_checked = False

    async def _get_redis(self) -> Any:
        settings = get_settings()
        if not settings.enable_redis_cache:
            return None
        if self._redis_checked:
            return self._redis
        self._redis_checked = True
        try:
            import redis.asyncio as aioredis

            client = aioredis.from_url(settings.redis_url, decode_responses=True, socket_timeout=1.5)
            await client.ping()
            self._redis = client
            logger.info("redis_connected")
        except Exception as exc:
            logger.warning("redis_unavailable_using_memory_fallback", error=str(exc))
            self._redis = None
        return self._redis

    async def get_json(self, key: str) -> Optional[Any]:
        client = await self._get_redis()
        if client is not None:
            try:
                raw = await client.get(key)
                return json.loads(raw) if raw else None
            except Exception as exc:
                logger.warning("redis_get_failed", key=key, error=str(exc))

        entry = self._memory_store.get(key)
        if not entry:
            return None
        expires_at, raw = entry
        if time.time() > expires_at:
            self._memory_store.pop(key, None)
            return None
        return json.loads(raw)

    async def set_json(self, key: str, value: Any, ttl_seconds: int = 300) -> None:
        raw = json.dumps(value, default=str)
        client = await self._get_redis()
        if client is not None:
            try:
                await client.setex(key, ttl_seconds, raw)
                return
            except Exception as exc:
                logger.warning("redis_set_failed", key=key, error=str(exc))

        self._memory_store[key] = (time.time() + ttl_seconds, raw)

    async def delete(self, key: str) -> None:
        self._memory_store.pop(key, None)
        client = await self._get_redis()
        if client is not None:
            try:
                await client.delete(key)
            except Exception:
                pass

    async def check_rate_limit(self, identifier: str, limit_per_minute: int) -> bool:
        """Return True if request is allowed, False if rate limit exceeded."""
        now = time.time()
        window_start = now - 60.0
        timestamps = [ts for ts in self._rate_store.get(identifier, []) if ts > window_start]
        if len(timestamps) >= limit_per_minute:
            self._rate_store[identifier] = timestamps
            return False
        timestamps.append(now)
        self._rate_store[identifier] = timestamps
        return True

    async def ping(self) -> str:
        client = await self._get_redis()
        if client is None:
            return "memory-fallback"
        try:
            await client.ping()
            return "redis-ok"
        except Exception:
            return "memory-fallback"


cache_service = CacheService()
