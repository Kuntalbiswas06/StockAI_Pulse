"""Notification center + test sends."""
from typing import Literal

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from pymongo import DESCENDING

from api.common import oid, ser
from api.deps import get_database, get_redis_dep, require_api_key
from notifications.notification_manager import NotificationManager

router = APIRouter(prefix="/api/notifications", tags=["notifications"], dependencies=[Depends(require_api_key)])


@router.get("")
async def list_notifications(status: str | None = None, channel: Literal["telegram", "email", "digest", "all"] = "all",
                             page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=100), db=Depends(get_database)) -> dict:
    flt: dict = {}
    if status:
        flt["status"] = {"$in": ["failed", "failed_permanent"]} if status == "failed" else status
    if channel != "all":
        flt["channel"] = channel
    total = await db["notifications"].count_documents(flt)
    items = await db["notifications"].find(flt).sort("created_at", DESCENDING).skip((page - 1) * page_size).limit(page_size).to_list(page_size)
    counts = {}
    for s in ("sent", "pending", "deferred", "failed", "failed_permanent", "skipped"):
        counts[s] = await db["notifications"].count_documents({"status": s})
    counts["failed"] += counts.pop("failed_permanent")
    return {"items": ser(items), "total": total, "page": page, "pages": max(1, -(-total // page_size)), "counts": counts}


@router.post("/test/{channel}")
async def test(channel: Literal["telegram", "email"], db=Depends(get_database), redis=Depends(get_redis_dep)) -> dict:
    async with httpx.AsyncClient() as http:
        return await NotificationManager(db, redis, http).send_test(channel)


@router.post("/{notification_id}/retry")
async def retry(notification_id: str, db=Depends(get_database), redis=Depends(get_redis_dep)) -> dict:
    n = await db["notifications"].find_one({"_id": oid(notification_id)})
    if not n:
        raise HTTPException(404, "notification not found")
    if n["status"] not in ("failed", "failed_permanent", "deferred"):
        raise HTTPException(409, f"cannot retry a notification in status '{n['status']}'")
    await db["notifications"].update_one({"_id": n["_id"]}, {"$set": {"status": "failed", "attempts": 0}})
    await redis.set(f"sp:sent:{n['event_id']}:{n['channel']}", "1", ex=7 * 86400)
    async with httpx.AsyncClient() as http:
        status = await NotificationManager(db, redis, http).deliver(n["_id"])
    return {"status": status}


@router.post("/digest")
async def send_digest(db=Depends(get_database), redis=Depends(get_redis_dep)) -> dict:
    async with httpx.AsyncClient() as http:
        return await NotificationManager(db, redis, http).send_daily_summary()
