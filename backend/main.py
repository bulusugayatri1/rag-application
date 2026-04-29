import logging

from fastapi import FastAPI
from backend.auth.routes import router as auth_router
from backend.config.settings import REDIS_REQUIRED
from backend.core.redis_client import check_redis_health
from backend.middleware.rate_limiter import RateLimiterMiddleware
from backend.rag.routes import router as rag_router

logger = logging.getLogger("backend.startup")
app = FastAPI()
app.add_middleware(RateLimiterMiddleware)


@app.on_event("startup")
async def startup_check_redis():
    redis_available = await check_redis_health()
    if not redis_available:
        message = "Redis is not available. Application startup aborted."
        if REDIS_REQUIRED:
            logger.error(message)
            raise RuntimeError(message)
        logger.warning("%s Running in degraded mode because REDIS_REQUIRED=false.", message)

app.include_router(auth_router)
app.include_router(rag_router)