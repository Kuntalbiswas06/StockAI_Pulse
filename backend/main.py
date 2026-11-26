"""StockPulse AI - FastAPI application entrypoint."""
import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from api import announcements, companies, dashboard, health, notifications_api, settings_api, stream, watchlist
from config.settings import get_settings
from database.mongo import close_client, ensure_indexes
from database.redis_client import close_redis, get_redis
from utils.logging import setup_logging

log = logging.getLogger("stockpulse.api")


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = get_settings()
    setup_logging(s.log_level)
    if not s.api_key:
        log.warning("API_KEY is empty: authentication is DISABLED (development only)")
    try:
        await ensure_indexes()
    except Exception:
        log.exception("Could not ensure indexes at startup (MongoDB down?). Continuing.")
    yield
    await close_client()
    await close_redis()
    log.info("API shut down cleanly")


app = FastAPI(
    title="StockPulse AI API", version="1.0.0",
    description="Self-hosted stock market intelligence. AI output is interpretation, not trading advice.",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware, allow_origins=get_settings().cors_origin_list,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"], allow_headers=["X-API-Key", "Content-Type"],
)


@app.middleware("http")
async def rate_limit(request: Request, call_next):
    """Fixed-window per-client limiter in Redis. Fails open if Redis is down (health must stay reachable)."""
    path = request.url.path
    if path.startswith("/api/") and not path.startswith(("/api/health/live", "/api/stream")):
        limit = get_settings().rate_limit_per_minute
        client = request.client.host if request.client else "unknown"
        try:
            r = get_redis()
            key = f"sp:rl:{client}:{int(time.time() // 60)}"
            n = await r.incr(key)
            if n == 1:
                await r.expire(key, 70)
            if n > limit:
                return JSONResponse({"detail": "rate limit exceeded"}, status_code=429, headers={"Retry-After": "30"})
        except Exception:
            pass
    return await call_next(request)


for r in (health.router, dashboard.router, announcements.router, watchlist.router, companies.router,
          notifications_api.router, settings_api.router, stream.router):
    app.include_router(r)
