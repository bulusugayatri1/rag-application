import time
import uuid
from typing import Optional

from fastapi import Request
from fastapi.responses import JSONResponse
from jose import JWTError
from redis.exceptions import RedisError
from starlette.middleware.base import BaseHTTPMiddleware

from backend.auth.auth import decode_token
from backend.config.settings import RATE_LIMIT_RULES
from backend.core.redis_client import get_redis_client
from backend.utils.logger import log_event

RATE_LIMIT_SCRIPT = """
local key = KEYS[1]
local now = tonumber(ARGV[1])
local window = tonumber(ARGV[2])
local limit = tonumber(ARGV[3])
local member = ARGV[4]
redis.call('ZREMRANGEBYSCORE', key, 0, now - window)
local count = redis.call('ZCARD', key)
if count >= limit then
    local oldest = redis.call('ZRANGE', key, 0, 0, 'WITHSCORES')
    return {0, oldest[2] or now}
end
redis.call('ZADD', key, now, member)
redis.call('PEXPIRE', key, window + 2000)
return {1, count + 1}
"""


def _get_client_ip(request: Request) -> str:
    x_forwarded_for = request.headers.get("x-forwarded-for")
    if x_forwarded_for:
        return x_forwarded_for.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


class RateLimiterMiddleware(BaseHTTPMiddleware):
    def __init__(self, app) -> None:
        super().__init__(app)
        self.redis = get_redis_client()
        self.rate_limit_script = self.redis.register_script(RATE_LIMIT_SCRIPT)

    async def dispatch(self, request: Request, call_next):
        route_key = f"{request.method}:{request.url.path}"
        limit_config = RATE_LIMIT_RULES.get(route_key)

        if limit_config is None:
            return await call_next(request)

        identifier = self._extract_identifier(request)
        try:
            is_allowed, oldest_request = await self._allow_request(identifier, route_key, limit_config)
        except RedisError as exc:
            retry_after = 1
            log_event("redis_unavailable", {
                "user_or_ip": identifier,
                "endpoint": request.url.path,
                "error": str(exc),
            })
            return JSONResponse(
                status_code=503,
                content={"error": "Redis unavailable", "retry_after": retry_after},
            )

        if not is_allowed:
            retry_after = max(0, (oldest_request + limit_config[1] * 1000 - int(time.time() * 1000)) / 1000)
            log_event("rate_limited", {
                "user_or_ip": identifier,
                "endpoint": request.url.path,
                "limit": limit_config[0],
                "window_seconds": limit_config[1],
                "retry_after": retry_after,
            })
            return JSONResponse(
                status_code=429,
                content={"error": "Rate limit exceeded", "retry_after": round(retry_after, 0)},
            )

        return await call_next(request)

    def _extract_identifier(self, request: Request) -> str:
        authorization = request.headers.get("authorization", "")
        if authorization.lower().startswith("bearer "):
            token = authorization.split(" ", 1)[1].strip()
            try:
                payload = decode_token(token)
                if payload and payload.get("sub"):
                    return f"user:{payload['sub']}"
            except JWTError:
                pass
        return f"ip:{_get_client_ip(request)}"

    async def _allow_request(self, identifier: str, route_key: str, limit_config: tuple) -> tuple:
        limit, window_seconds = limit_config
        redis_key = f"rate:{identifier}:{route_key}"
        member = f"{int(time.time() * 1000)}:{uuid.uuid4().hex}"
        result = await self.rate_limit_script(
            keys=[redis_key],
            args=[str(int(time.time() * 1000)), str(window_seconds * 1000), str(limit), member],
        )
        return bool(result[0]), int(result[1])
