from fastapi import Depends, HTTPException, Request
from redis.exceptions import RedisError

from backend.auth.routes import get_current_user
from backend.services.usage_service import is_token_limit_exceeded
from backend.utils.logger import log_event


async def enforce_query_token_limit(
    request: Request,
    user=Depends(get_current_user),
):
    if request.url.path != "/query" or request.method.upper() != "POST":
        return

    username = user["sub"].strip()
    role = user["role"].strip()
    try:
        exceeded = await is_token_limit_exceeded(username, role)
    except RedisError as exc:
        log_event("redis_unavailable", {
            "user": username,
            "path": request.url.path,
            "error": str(exc),
        })
        raise HTTPException(status_code=503, detail="Redis unavailable")

    if exceeded:
        log_event("token_limit_blocked", {
            "user": username,
            "role": role,
            "path": request.url.path,
        })
        raise HTTPException(status_code=403, detail="Token limit exceeded")

    return
