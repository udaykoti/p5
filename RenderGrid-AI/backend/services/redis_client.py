"""Redis client factory for later phases (no queue or scheduling logic yet)."""

from functools import lru_cache

import redis

from backend.config import get_settings


@lru_cache(maxsize=1)
def get_redis_client() -> redis.Redis:
    """Return a cached Redis client configured strictly from REDIS_URL."""
    settings = get_settings()
    return redis.Redis.from_url(
        settings.redis_url,
        decode_responses=True,
        socket_connect_timeout=5,
        socket_timeout=5,
    )


def ping_redis() -> bool:
    """Check whether the configured Redis server responds to PING."""
    try:
        return bool(get_redis_client().ping())
    except redis.RedisError:
        return False
