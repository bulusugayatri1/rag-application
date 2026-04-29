import logging
import asyncio

import redis.asyncio as redis
from redis.exceptions import RedisError

from backend.config.settings import REDIS_URL

logger = logging.getLogger("backend.redis")
_redis_client: redis.Redis | None = None


def get_redis_client() -> redis.Redis:
    global _redis_client
    if _redis_client is None:
        _redis_client = redis.from_url(REDIS_URL, decode_responses=True)
    return _redis_client


async def check_redis_health() -> bool:
    client = get_redis_client()
    try:
        response = await asyncio.wait_for(client.ping(), timeout=2.0)
        return bool(response)
    except (RedisError, asyncio.TimeoutError) as exc:
        logger.error("Redis health check failed: %s", exc)
        return False
