"""Company research: profile, announcement history, AI history, event timeline."""
import re

from fastapi import APIRouter, Depends, HTTPException, Query
from pymongo import DESCENDING

from api.common import LIST_PROJECTION, ser
from api.deps import get_database, require_api_key

router = APIRouter(prefix="/api/companies", tags=["companies"], dependencies=[Depends(require_api_key)])


@router.get("/search")
async def search(q: str = Query(min_length=1, max_length=60), db=Depends(get_database)) -> dict:
    rx = {"$regex": re.escape(q.strip()), "$options": "i"}
    pipeline = [
        {"$match": {"$or": [{"ticker": rx}, {"company": rx}, {"security_code": rx}], "ticker": {"$ne": None}}},
        {"$group": {"_id": {"ticker": "$ticker", "market": "$market"}, "company": {"$last": "$company"},
                    "exchanges": {"$addToSet": "$exchange"}, "count": {"$sum": 1}, "last_seen": {"$max": "$detected_at"}}},
        {"$sort": {"count": -1}}, {"$limit": 20},
    ]
    rows = await db["announcements"].aggregate(pipeline).to_list(20)
    return {"items": ser([{"ticker": r["_id"]["ticker"], "market": r["_id"]["market"], "company": r["company"],
                           "exchanges": sorted(r["exchanges"]), "announcements": r["count"], "last_seen": r["last_seen"]} for r in rows])}


@router.get("/{ticker}")
async def company(ticker: str, page: int = Query(1, ge=1), page_size: int = Query(30, ge=1, le=100), db=Depends(get_database)) -> dict:
    t = ticker.upper()
    flt = {"$or": [{"ticker": t}, {"security_code": t}], "status": {"$ne": "linked"}}
    total = await db["announcements"].count_documents(flt)
    if total == 0:
        raise HTTPException(404, f"no announcements stored for {t}")
    items = await db["announcements"].find(flt, LIST_PROJECTION).sort("detected_at", DESCENDING).skip((page - 1) * page_size).limit(page_size).to_list(page_size)
    first = items[0]
    exchanges = await db["announcements"].distinct("exchange", flt)
    cats = await db["announcements"].aggregate([{"$match": flt}, {"$group": {"_id": "$category", "n": {"$sum": 1}}}, {"$sort": {"n": -1}}, {"$limit": 8}]).to_list(8)
    sent = await db["announcements"].aggregate([{"$match": {**flt, "ai_sentiment": {"$ne": None}}}, {"$group": {"_id": "$ai_sentiment", "n": {"$sum": 1}}}]).to_list(10)
    results = await db["announcements"].find({**flt, "ai_event_type": {"$regex": "result", "$options": "i"}}, LIST_PROJECTION).sort("detected_at", DESCENDING).limit(10).to_list(10)
    wl = await db["watchlist"].find_one({"$or": [{"symbol": t}]})
    return ser({
        "profile": {"ticker": t, "company": first.get("company"), "market": first["market"], "exchanges": sorted(exchanges),
                    "cik": next((i.get("cik") for i in items if i.get("cik")), None),
                    "security_code": next((i.get("security_code") for i in items if i.get("security_code")), None),
                    "announcement_count": total, "on_watchlist": wl is not None, "watchlist_id": wl["_id"] if wl else None,
                    "top_categories": [{"category": c["_id"], "count": c["n"]} for c in cats if c["_id"]],
                    "sentiment_mix": {s["_id"]: s["n"] for s in sent}},
        "announcements": items, "financial_results": results,
        "timeline": [{"id": i["_id"], "at": i.get("published_at") or i["detected_at"], "headline": i["headline"], "event_type": i.get("ai_event_type") or i.get("category"),
                      "importance": i.get("ai_importance"), "sentiment": i.get("ai_sentiment")} for i in items],
        "page": page, "page_size": page_size, "pages": max(1, -(-total // page_size)),
    })
