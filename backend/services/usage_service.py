import calendar
import datetime
from typing import Dict

from redis.exceptions import RedisError
from backend.config.settings import FREE_USER_DAILY_TOKEN_LIMIT, TOKEN_USAGE_WARNING_THRESHOLD, FREE_USER_ROLES
from backend.core.redis_client import get_redis_client
from backend.utils.logger import log_event

USAGE_DAILY_PREFIX = "rag:usage:daily"
USAGE_MONTHLY_PREFIX = "rag:usage:monthly"


def _normalize_user_id(user_id: str) -> str:
    return user_id.strip().lower()


def _daily_key(user_id: str) -> str:
    return f"{USAGE_DAILY_PREFIX}:{_normalize_user_id(user_id)}:{datetime.date.today().isoformat()}"


def _monthly_key(user_id: str) -> str:
    return f"{USAGE_MONTHLY_PREFIX}:{_normalize_user_id(user_id)}:{datetime.date.today().strftime('%Y-%m')}"


def _seconds_until_midnight() -> int:
    now = datetime.datetime.utcnow()
    tomorrow = now + datetime.timedelta(days=1)
    midnight = datetime.datetime(year=tomorrow.year, month=tomorrow.month, day=tomorrow.day)
    return int((midnight - now).total_seconds())


def _seconds_until_month_end() -> int:
    now = datetime.datetime.utcnow()
    days_in_month = calendar.monthrange(now.year, now.month)[1]
    month_end = datetime.datetime(year=now.year, month=now.month, day=days_in_month) + datetime.timedelta(days=1)
    return int((month_end - now).total_seconds())


async def get_usage_summary(user_id: str) -> Dict[str, int]:
    redis_client = get_redis_client()
    daily_key = _daily_key(user_id)
    monthly_key = _monthly_key(user_id)

    raw = await redis_client.hmget(
        daily_key,
        "prompt_tokens",
        "completion_tokens",
        "total_tokens",
    )
    raw_monthly = await redis_client.hmget(
        monthly_key,
        "prompt_tokens",
        "completion_tokens",
        "total_tokens",
    )

    return {
        "daily_prompt_tokens": int(raw[0] or 0),
        "daily_completion_tokens": int(raw[1] or 0),
        "daily_total_tokens": int(raw[2] or 0),
        "monthly_prompt_tokens": int(raw_monthly[0] or 0),
        "monthly_completion_tokens": int(raw_monthly[1] or 0),
        "monthly_total_tokens": int(raw_monthly[2] or 0),
    }


async def is_token_limit_exceeded(user_id: str, role: str) -> bool:
    if role not in FREE_USER_ROLES:
        return False

    summary = await get_usage_summary(user_id)
    return summary["daily_total_tokens"] >= FREE_USER_DAILY_TOKEN_LIMIT


async def check_token_allowance(user_id: str, role: str) -> Dict[str, int]:
    summary = await get_usage_summary(user_id)
    if role in FREE_USER_ROLES and summary["daily_total_tokens"] >= FREE_USER_DAILY_TOKEN_LIMIT:
        return summary
    return summary


async def increment_token_usage(user_id: str, prompt_tokens: int, completion_tokens: int) -> Dict[str, int]:
    if prompt_tokens < 0 or completion_tokens < 0:
        raise ValueError("Token counts must be non-negative")

    total_tokens = prompt_tokens + completion_tokens
    if total_tokens <= 0:
        return await get_usage_summary(user_id)

    redis_client = get_redis_client()
    daily_key = _daily_key(user_id)
    monthly_key = _monthly_key(user_id)
    daily_ttl = _seconds_until_midnight()
    monthly_ttl = _seconds_until_month_end()

    async with redis_client.pipeline(transaction=True) as pipe:
        pipe.hincrby(daily_key, "prompt_tokens", prompt_tokens)
        pipe.hincrby(daily_key, "completion_tokens", completion_tokens)
        pipe.hincrby(daily_key, "total_tokens", total_tokens)
        pipe.expire(daily_key, daily_ttl)
        pipe.hincrby(monthly_key, "prompt_tokens", prompt_tokens)
        pipe.hincrby(monthly_key, "completion_tokens", completion_tokens)
        pipe.hincrby(monthly_key, "total_tokens", total_tokens)
        pipe.expire(monthly_key, monthly_ttl)
        result = await pipe.execute()

    daily_total = int(result[2] or 0)
    monthly_total = int(result[6] or 0)

    if daily_total >= FREE_USER_DAILY_TOKEN_LIMIT * TOKEN_USAGE_WARNING_THRESHOLD:
        log_event("token_usage_spike", {
            "user": user_id,
            "daily_total_tokens": daily_total,
            "monthly_total_tokens": monthly_total,
            "limit": FREE_USER_DAILY_TOKEN_LIMIT,
        })

    return {
        "daily_total_tokens": daily_total,
        "monthly_total_tokens": monthly_total,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "total_tokens": total_tokens,
    }
