"""Shared FastAPI dependencies: API-key auth."""
import hmac

from fastapi import Header, HTTPException, status

from config.settings import get_settings


async def require_api_key(x_api_key: str | None = Header(default=None)) -> None:
    expected = get_settings().api_key
    if not expected:  # auth disabled (development only)
        return
    if not x_api_key or not hmac.compare_digest(x_api_key, expected):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or missing API key")


def get_database():
    from database.mongo import get_db
    return get_db()


def get_redis_dep():
    from database.redis_client import get_redis
    return get_redis()
