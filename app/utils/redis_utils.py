import redis.asyncio as aioredis

from app.config import settings
from app.utils import logger

_redis: aioredis.Redis | None = None


async def connect_redis() -> None:
    global _redis
    _redis = aioredis.from_url(
        settings.redis_url,
        decode_responses=True,
    )
    await _redis.ping()
    logger.info(f"Connected to Redis at {settings.redis_url}")


async def close_redis() -> None:
    global _redis
    if _redis is not None:
        await _redis.aclose()
        logger.info("Redis connection closed")
    _redis = None


async def redis_health() -> bool:
    global _redis

    if _redis is None:
        return False

    try:
        return await _redis.ping()
    except Exception:
        logger.exception("Redis health check failed")
        return False