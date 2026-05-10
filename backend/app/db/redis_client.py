import json
from typing import Any, Optional
import redis.asyncio as aioredis
from app.core.config import settings

_pool: Optional[aioredis.ConnectionPool] = None


async def get_redis_pool() -> aioredis.ConnectionPool:
    global _pool
    if _pool is None:
        _pool = aioredis.ConnectionPool.from_url(
            settings.REDIS_URL,
            max_connections=settings.REDIS_POOL_SIZE,
            decode_responses=True,
        )
    return _pool


async def get_redis() -> aioredis.Redis:
    pool = await get_redis_pool()
    return aioredis.Redis(connection_pool=pool)


# ─── Pub/Sub channel names ────────────────────────────────────────────────────

def match_channel(match_id: str) -> str:
    return f"livro:match:{match_id}"

ALERTS_CHANNEL = "livro:alerts"
GLOBAL_CHANNEL = "livro:global"


# ─── Cache helpers ────────────────────────────────────────────────────────────

class RedisCache:
    def __init__(self, redis: aioredis.Redis):
        self.r = redis

    async def set_json(self, key: str, value: Any, ttl: int = 60) -> None:
        await self.r.setex(key, ttl, json.dumps(value, default=str))

    async def get_json(self, key: str) -> Optional[Any]:
        raw = await self.r.get(key)
        return json.loads(raw) if raw else None

    async def publish(self, channel: str, message: Any) -> None:
        await self.r.publish(channel, json.dumps(message, default=str))

    async def incr_rate(self, key: str, window: int = 60) -> int:
        """Sliding window rate counter. Returns count in the window."""
        pipe = self.r.pipeline()
        pipe.incr(key)
        pipe.expire(key, window)
        results = await pipe.execute()
        return results[0]
