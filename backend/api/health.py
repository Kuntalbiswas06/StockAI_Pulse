"""Health endpoints. /live is unauthenticated (Docker healthcheck); /services needs the API key."""
import time

import httpx
from fastapi import APIRouter, Depends

from api.deps import require_api_key
from config.settings import get_settings
from database.mongo import get_db
from database.redis_client import (GROUP_ANALYSIS, STREAM_ANALYSIS, STREAM_DEAD, STREAM_NOTIFY, get_redis)

router = APIRouter(prefix="/api/health", tags=["health"])


@router.get("/live")
async def live() -> dict:
    return {"status": "ok"}


async def _timed(coro) -> dict:
    t0 = time.perf_counter()
    try:
        detail = await coro
        return {"status": "up", "latency_ms": round((time.perf_counter() - t0) * 1000), **(detail or {})}
    except Exception as exc:  # report honestly, never raise
        return {"status": "down", "error": type(exc).__name__ + ": " + str(exc)[:200]}


@router.get("/services", dependencies=[Depends(require_api_key)])
async def services() -> dict:
    s = get_settings()

    async def mongo():
        await get_db().command("ping")

    async def redis():
        r = get_redis()
        await r.ping()
        return {
            "analysis_queue": await r.xlen(STREAM_ANALYSIS),
            "notify_queue": await r.xlen(STREAM_NOTIFY),
            "dead_letters": await r.xlen(STREAM_DEAD),
        }

    async def ollama():
        async with httpx.AsyncClient(timeout=3) as c:
            r = await c.get(f"{s.ollama_base_url}/api/tags")
            r.raise_for_status()
            models = [m["name"] for m in r.json().get("models", [])]
        return {"models": models, "configured_model": s.ollama_model,
                "model_installed": any(m == s.ollama_model or m.startswith(s.ollama_model + ":") for m in models)}

    result = {"mongodb": await _timed(mongo()), "redis": await _timed(redis()), "ollama": await _timed(ollama())}
    health = await get_db()["source_health"].find({}, {"_id": 0}).to_list(50) if result["mongodb"]["status"] == "up" else []
    ai_worker = [h for h in health if h.get("source") == "ai-worker"]
    result["ai_worker"] = ai_worker[0] if ai_worker else {"status": "unknown", "note": "no heartbeat yet"}
    result["collectors"] = [h for h in health if h.get("source") != "ai-worker"]
    return result
