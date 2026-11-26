"""Watchlist CRUD + per-stock activity."""
import re
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from pymongo import DESCENDING
from pymongo.errors import DuplicateKeyError

from api.common import LIST_PROJECTION, oid, ser
from api.deps import get_database, require_api_key
from services.watchlist import watchlist_query
from utils.timeutil import utcnow

router = APIRouter(prefix="/api/watchlist", tags=["watchlist"], dependencies=[Depends(require_api_key)])
_SYMBOL = re.compile(r"^[A-Z0-9&\-\.]{1,20}$")


class WatchIn(BaseModel):
    exchange: Literal["NSE", "BSE", "US"]
    symbol: str = Field(min_length=1, max_length=20)
    name: str | None = Field(default=None, max_length=120)
    aliases: list[str] = Field(default_factory=list, max_length=5)
    priority: Literal["normal", "high"] = "normal"
    min_importance: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"] | None = None

    @field_validator("symbol")
    @classmethod
    def _sym(cls, v: str) -> str:
        v = v.strip().upper()
        if not _SYMBOL.match(v):
            raise ValueError("symbol may contain letters, digits, & - . only")
        return v


class WatchPatch(BaseModel):
    name: str | None = None
    aliases: list[str] | None = None
    priority: Literal["normal", "high"] | None = None
    min_importance: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL", "DEFAULT"] | None = None


@router.get("")
async def list_watchlist(db=Depends(get_database)) -> dict:
    entries = await db["watchlist"].find({}).sort([("exchange", 1), ("symbol", 1)]).to_list(1000)
    out = []
    for e in entries:
        flt = watchlist_query([e])
        latest = await db["announcements"].find({"status": {"$ne": "linked"}, **flt}, LIST_PROJECTION).sort("detected_at", DESCENDING).limit(1).to_list(1)
        e["announcement_count"] = await db["announcements"].count_documents({"status": {"$ne": "linked"}, **flt})
        e["latest"] = latest[0] if latest else None
        out.append(e)
    return {"items": ser(out)}


@router.post("", status_code=201)
async def add(body: WatchIn, db=Depends(get_database)) -> dict:
    doc = {**body.model_dump(), "created_at": utcnow()}
    doc["aliases"] = [a.strip() for a in doc["aliases"] if a.strip()]
    if await db["watchlist"].count_documents({"exchange": body.exchange, "symbol": body.symbol}, limit=1):
        raise HTTPException(409, f"{body.symbol} is already on the watchlist")
    try:
        res = await db["watchlist"].insert_one(doc)
    except DuplicateKeyError:
        raise HTTPException(409, f"{body.symbol} is already on the watchlist") from None
    doc["_id"] = res.inserted_id
    return ser(doc)


@router.patch("/{entry_id}")
async def update(entry_id: str, body: WatchPatch, db=Depends(get_database)) -> dict:
    patch = {k: v for k, v in body.model_dump(exclude_unset=True).items()}
    if patch.get("min_importance") == "DEFAULT":
        patch["min_importance"] = None
    if not patch:
        raise HTTPException(422, "nothing to update")
    res = await db["watchlist"].find_one_and_update({"_id": oid(entry_id)}, {"$set": patch}, return_document=True)
    if not res:
        raise HTTPException(404, "not on watchlist")
    return ser(res)


@router.delete("/{entry_id}", status_code=204)
async def remove(entry_id: str, db=Depends(get_database)) -> None:
    r = await db["watchlist"].delete_one({"_id": oid(entry_id)})
    if r.deleted_count == 0:
        raise HTTPException(404, "not on watchlist")


@router.get("/suggest")
async def suggest(q: str, db=Depends(get_database)) -> dict:
    """Autocomplete from companies we have actually seen (so the user can add them to the watchlist)."""
    q = q.strip()[:50]
    if len(q) < 2:
        return {"items": []}
    rx = {"$regex": re.escape(q), "$options": "i"}
    seen: dict[tuple, dict] = {}
    cur = db["announcements"].find({"$or": [{"ticker": rx}, {"company": rx}], "ticker": {"$ne": None}},
                                   {"ticker": 1, "company": 1, "exchange": 1, "market": 1, "security_code": 1}).sort("detected_at", DESCENDING).limit(300)
    async for a in cur:
        grp = "US" if a["market"] == "US" else a["exchange"]
        if grp not in ("NSE", "BSE", "US"):
            continue
        seen.setdefault((grp, a["ticker"]), {"exchange": grp, "symbol": a["ticker"], "name": a.get("company")})
        if len(seen) >= 15:
            break
    return {"items": list(seen.values())}
