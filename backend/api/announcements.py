"""News terminal, search and AI-intelligence endpoints."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pymongo import DESCENDING

from api.common import LIST_PROJECTION, and_filters, oid, parse_day, search_filter, ser
from api.deps import get_database, get_redis_dep, require_api_key
from database.redis_client import STREAM_ANALYSIS
from services.runtime_config import get_runtime
from services.watchlist import match_watchlist, watchlist_query

router = APIRouter(prefix="/api/announcements", tags=["announcements"], dependencies=[Depends(require_api_key)])

SENTIMENT_GROUPS = {
    "positive": ["POSITIVE", "STRONGLY_POSITIVE"], "negative": ["NEGATIVE", "STRONGLY_NEGATIVE"],
    "neutral": ["NEUTRAL", "UNCERTAIN"],
}


async def build_filter(db, *, market, exchange, sentiment, importance, watchlist_only, q, ticker, category, event_type,
                       date_from, date_to, analysed, include_linked=False) -> dict:
    f: dict = {}
    if not include_linked:
        f["status"] = {"$ne": "linked"}          # one row per event; extra sources are shown in the detail view
    if market:
        f["market"] = market
    if exchange:
        f["exchange"] = exchange
    if sentiment:
        f["ai_sentiment"] = {"$in": SENTIMENT_GROUPS.get(sentiment.lower(), [sentiment.upper()])}
    if importance:
        f["ai_importance"] = {"$in": [i.strip().upper() for i in importance.split(",")]}
    if ticker:
        f["$or"] = [{"ticker": ticker.upper()}, {"security_code": ticker.upper()}]
    if category:
        f["category"] = {"$regex": category, "$options": "i"}
    if event_type:
        f["ai_event_type"] = {"$regex": event_type, "$options": "i"}
    if analysed is not None:
        f["status"] = "analysed" if analysed else {"$in": ["pending", "analysis_failed"]}
    dt: dict = {}
    if (a := parse_day(date_from)):
        dt["$gte"] = a
    if (b := parse_day(date_to, end=True)):
        dt["$lte"] = b
    if dt:
        f["detected_at"] = dt
    wl_part = {}
    if watchlist_only:
        wl_part = watchlist_query(await db["watchlist"].find({}).to_list(1000))
    return and_filters(f, wl_part, search_filter(q))


@router.get("")
async def list_announcements(
    market: Literal["IN", "US", "GLOBAL"] | None = None,
    exchange: Literal["NSE", "BSE", "NYSE", "NASDAQ", "SEC", "NEWS"] | None = None,
    sentiment: str | None = Query(None, description="positive|negative|neutral or an exact sentiment label"),
    importance: str | None = Query(None, description="comma separated: CRITICAL,HIGH"),
    watchlist_only: bool = False, q: str | None = None, ticker: str | None = None, category: str | None = None,
    event_type: str | None = None, date_from: str | None = None, date_to: str | None = None,
    analysed: bool | None = None, sort: Literal["detected", "published"] = "detected",
    page: int = Query(1, ge=1, le=1000), page_size: int = Query(25, ge=1, le=100), db=Depends(get_database),
) -> dict:
    flt = await build_filter(db, market=market, exchange=exchange, sentiment=sentiment, importance=importance,
                             watchlist_only=watchlist_only, q=q, ticker=ticker, category=category, event_type=event_type,
                             date_from=date_from, date_to=date_to, analysed=analysed)
    total = await db["announcements"].count_documents(flt)
    sort_field = "detected_at" if sort == "detected" else "published_at"
    cur = db["announcements"].find(flt, LIST_PROJECTION).sort(sort_field, DESCENDING).skip((page - 1) * page_size).limit(page_size)
    items = await cur.to_list(page_size)
    wl = await db["watchlist"].find({}).to_list(1000)
    event_ids = [i["event_id"] for i in items if i.get("event_id")]
    counts = {e["_id"]: len(e.get("sources", [])) async for e in db["events"].find({"_id": {"$in": event_ids}}, {"sources": 1})}
    for i in items:
        i["watchlist"] = match_watchlist(i, wl) is not None
        i["source_count"] = counts.get(i.get("event_id"), 1)
    return {"items": ser(items), "total": total, "page": page, "page_size": page_size,
            "pages": max(1, -(-total // page_size))}


@router.get("/latest-id")
async def latest(db=Depends(get_database)) -> dict:
    d = await db["announcements"].find_one({}, {"_id": 1, "detected_at": 1}, sort=[("detected_at", DESCENDING)])
    return ser({"id": d["_id"], "detected_at": d["detected_at"]}) if d else {"id": None, "detected_at": None}


@router.get("/{announcement_id}")
async def get_announcement(announcement_id: str, db=Depends(get_database)) -> dict:
    ann = await db["announcements"].find_one({"_id": oid(announcement_id)}, {"content_hash": 0})
    if not ann:
        raise HTTPException(404, "announcement not found")
    analysis = await db["analyses"].find_one({"announcement_id": ann["_id"]})
    event = await db["events"].find_one({"_id": ann["event_id"]}) if ann.get("event_id") else None
    wl = match_watchlist(ann, await db["watchlist"].find({}).to_list(1000))
    rt = await get_runtime(db)
    return ser({"announcement": ann, "analysis": analysis, "event": event, "watchlist": wl, "timezone": rt["timezone"]})


@router.post("/{announcement_id}/reanalyze")
async def reanalyze(announcement_id: str, db=Depends(get_database), redis=Depends(get_redis_dep)) -> dict:
    """Re-queue an announcement for AI analysis (e.g. after changing model or after Ollama was down)."""
    _id = oid(announcement_id)
    if not await db["announcements"].count_documents({"_id": _id}, limit=1):
        raise HTTPException(404, "announcement not found")
    await db["analyses"].delete_one({"announcement_id": _id})
    await db["announcements"].update_one({"_id": _id}, {"$set": {"status": "pending", "analysis_error": None},
                                                         "$unset": {"ai_sentiment": "", "ai_importance": "", "ai_event_type": "", "ai_summary": ""}})
    try:
        await redis.xadd(STREAM_ANALYSIS, {"announcement_id": str(_id), "attempt": "0"})
    except Exception as exc:
        raise HTTPException(503, f"queue unavailable (Redis): {type(exc).__name__}") from None
    return {"queued": True}
