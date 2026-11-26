"""Dashboard KPIs."""
from datetime import timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends
from pymongo import DESCENDING

from api.common import LIST_PROJECTION, ser
from api.deps import get_database, get_redis_dep, require_api_key
from database.redis_client import STREAM_ANALYSIS, STREAM_DEAD, STREAM_NOTIFY
from services.runtime_config import get_runtime
from services.watchlist import match_watchlist, watchlist_query
from utils.timeutil import utcnow

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"], dependencies=[Depends(require_api_key)])


@router.get("")
async def dashboard(db=Depends(get_database), redis=Depends(get_redis_dep)) -> dict:
    rt = await get_runtime(db)
    tz = ZoneInfo(rt["timezone"])
    local_midnight = utcnow().astimezone(tz).replace(hour=0, minute=0, second=0, microsecond=0)
    since = local_midnight.astimezone(ZoneInfo("UTC"))
    base = {"status": {"$ne": "linked"}}
    today = {**base, "detected_at": {"$gte": since}}
    A = db["announcements"]
    wl = await db["watchlist"].find({}).to_list(1000)

    async def count(extra: dict) -> int:
        return await A.count_documents({**today, **extra})

    tickers = await A.distinct("ticker", {"ticker": {"$ne": None}})
    codes = await A.distinct("security_code", {"security_code": {"$ne": None}})
    wl_today = 0
    if wl:
        wl_today = await A.count_documents({**today, **watchlist_query(wl)})
    latest = await A.find({**base, "ai_importance": {"$in": ["CRITICAL", "HIGH"]}}, LIST_PROJECTION).sort("detected_at", DESCENDING).limit(8).to_list(8)
    for i in latest:
        i["watchlist"] = match_watchlist(i, wl) is not None
    pending = await A.count_documents({"status": "pending"})
    failed = await A.count_documents({"status": "analysis_failed"})
    try:
        queue = {"analysis": await redis.xlen(STREAM_ANALYSIS), "notify": await redis.xlen(STREAM_NOTIFY), "dead": await redis.xlen(STREAM_DEAD)}
    except Exception:
        queue = None
    sentiment_by_hour = []
    for h in range(11, -1, -1):
        start = utcnow().replace(minute=0, second=0, microsecond=0) - timedelta(hours=h)
        rng = {"detected_at": {"$gte": start, "$lt": start + timedelta(hours=1)}, "status": {"$ne": "linked"}}
        sentiment_by_hour.append({
            "hour": start.astimezone(tz).strftime("%H:00"),
            "positive": await A.count_documents({**rng, "ai_sentiment": {"$in": ["POSITIVE", "STRONGLY_POSITIVE"]}}),
            "negative": await A.count_documents({**rng, "ai_sentiment": {"$in": ["NEGATIVE", "STRONGLY_NEGATIVE"]}}),
            "neutral": await A.count_documents({**rng, "ai_sentiment": {"$in": ["NEUTRAL", "UNCERTAIN"]}}),
        })
    health = await db["source_health"].find({}, {"_id": 0}).to_list(100)
    return ser({
        "monitored_companies": len(set(tickers) | set(codes)), "watchlist_size": len(wl),
        "today": {"total": await count({}), "critical": await count({"ai_importance": "CRITICAL"}),
                  "high": await count({"ai_importance": "HIGH"}),
                  "positive": await count({"ai_sentiment": {"$in": ["POSITIVE", "STRONGLY_POSITIVE"]}}),
                  "negative": await count({"ai_sentiment": {"$in": ["NEGATIVE", "STRONGLY_NEGATIVE"]}}),
                  "watchlist": wl_today},
        "ai": {"waiting": pending, "failed": failed, "analysed_total": await A.count_documents({"status": "analysed"})},
        "queue": queue, "latest_important": latest, "sentiment_by_hour": sentiment_by_hour, "sources": health,
        "timezone": rt["timezone"],
    })
