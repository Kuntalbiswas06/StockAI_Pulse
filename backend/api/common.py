"""Serialisation + query helpers shared by routers."""
import re
from datetime import datetime, timezone
from typing import Any

from bson import ObjectId
from fastapi import HTTPException

from config.settings import get_settings


def oid(value: str) -> ObjectId:
    try:
        return ObjectId(value)
    except Exception:
        raise HTTPException(404, "not found") from None


def iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def ser(obj: Any) -> Any:
    """Make Mongo documents JSON-safe (ObjectId->str, datetime->UTC ISO)."""
    if isinstance(obj, dict):
        return {("id" if k == "_id" else k): ser(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [ser(v) for v in obj]
    if isinstance(obj, ObjectId):
        return str(obj)
    if isinstance(obj, datetime):
        return iso(obj)
    return obj


# fields of an announcement that the list views need (raw payloads stay out of list responses)
LIST_PROJECTION = {"raw": 0, "body_text": 0, "content_hash": 0, "dedupe_key": 0}


def search_filter(q: str | None) -> dict[str, Any]:
    q = (q or "").strip()[:200]
    if not q:
        return {}
    if get_settings().text_search:
        return {"$text": {"$search": q}}
    parts = [re.escape(t) for t in q.split() if t]
    return {"$and": [{"$or": [{"headline": {"$regex": t, "$options": "i"}}, {"company": {"$regex": t, "$options": "i"}},
                              {"ticker": {"$regex": t, "$options": "i"}}]} for t in parts]}


def and_filters(*parts: dict[str, Any]) -> dict[str, Any]:
    parts = tuple(p for p in parts if p)
    if not parts:
        return {}
    return parts[0] if len(parts) == 1 else {"$and": list(parts)}


def parse_day(value: str | None, end: bool = False) -> datetime | None:
    if not value:
        return None
    try:
        d = datetime.fromisoformat(value)
    except ValueError:
        raise HTTPException(422, f"invalid date '{value}', use YYYY-MM-DD") from None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    if end and len(value) <= 10:
        d = d.replace(hour=23, minute=59, second=59)
    return d
