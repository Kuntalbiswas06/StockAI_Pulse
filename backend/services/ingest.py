"""Ingest pipeline: dedupe -> store -> unify into events -> enqueue for AI analysis.

Collection never depends on AI: records are persisted first, then queued. If Redis is down the
announcement stays in Mongo with status="pending" and `requeue_pending()` picks it up later.
"""
import json
import logging
from datetime import timedelta
from enum import Enum
from typing import Any

from pymongo.errors import DuplicateKeyError

from database.redis_client import PUBSUB_LIVE, STREAM_ANALYSIS
from models.announcement import RawAnnouncement
from services.dedup import canonical_url, content_hash, dedupe_key, similarity
from utils.timeutil import utcnow

log = logging.getLogger(__name__)
SIMILARITY_THRESHOLD = 0.85
SIMILARITY_WINDOW = timedelta(hours=48)


class IngestResult(str, Enum):
    NEW = "new"
    DUPLICATE = "duplicate"          # same source id already stored
    LINKED = "linked"                # same event reported by another source


async def _find_cross_source_match(db, ann: RawAnnouncement, chash: str, curl: str | None) -> dict | None:
    q: list[dict[str, Any]] = [{"content_hash": chash}]
    if curl:
        q.append({"canonical_url": curl})
    match = await db["announcements"].find_one(
        {"$or": q, "source_family": {"$ne": ann.family}, "status": {"$ne": "linked"}}
    )
    if match:
        return match
    # fuzzy: same ticker, recent, different source family
    if ann.ticker:
        since = utcnow() - SIMILARITY_WINDOW
        cursor = db["announcements"].find(
            {"ticker": ann.ticker, "detected_at": {"$gte": since},
             "source_family": {"$ne": ann.family}, "status": {"$ne": "linked"}},
            {"headline": 1, "event_id": 1},
        ).limit(50)
        async for cand in cursor:
            if similarity(ann.headline, cand["headline"]) >= SIMILARITY_THRESHOLD:
                return cand
    return None


async def ingest(db, redis, ann: RawAnnouncement) -> tuple[IngestResult, Any]:
    now = utcnow()
    key = dedupe_key(ann.source, ann.source_id)
    chash = content_hash(ann.company, ann.ticker, ann.headline)
    curl = canonical_url(ann.url)

    doc: dict[str, Any] = {
        **ann.model_dump(),
        "dedupe_key": key, "content_hash": chash, "canonical_url": curl,
        "source_family": ann.family,
        "detected_at": now, "processed_at": None, "notified_at": None,
        "status": "pending",
    }

    if await db["announcements"].count_documents({"dedupe_key": key}, limit=1):
        return IngestResult.DUPLICATE, None

    match = await _find_cross_source_match(db, ann, chash, curl)
    source_ref = {"source": ann.source, "url": ann.url, "published_at": ann.published_at, "detected_at": now}

    if match and match.get("event_id"):
        doc["status"], doc["event_id"] = "linked", match["event_id"]
        try:
            res = await db["announcements"].insert_one(doc)
        except DuplicateKeyError:
            return IngestResult.DUPLICATE, None
        await db["events"].update_one(
            {"_id": match["event_id"]},
            {"$push": {"sources": {**source_ref, "announcement_id": res.inserted_id}},
             "$set": {"last_seen_at": now}},
        )
        return IngestResult.LINKED, res.inserted_id

    try:
        res = await db["announcements"].insert_one(doc)
    except DuplicateKeyError:
        return IngestResult.DUPLICATE, None
    ann_id = res.inserted_id
    ev = await db["events"].find_one_and_update(
        {"fingerprint": chash},
        {"$setOnInsert": {"fingerprint": chash, "ticker": ann.ticker, "company": ann.company,
                          "first_seen_at": now, "primary_announcement_id": ann_id},
         "$push": {"sources": {**source_ref, "announcement_id": ann_id}},
         "$set": {"last_seen_at": now}},
        upsert=True, return_document=True,
    )
    await db["announcements"].update_one({"_id": ann_id}, {"$set": {"event_id": ev["_id"]}})
    await _enqueue(db, redis, ann_id)
    return IngestResult.NEW, ann_id


async def _enqueue(db, redis, ann_id) -> bool:
    try:
        await redis.xadd(STREAM_ANALYSIS, {"announcement_id": str(ann_id), "attempt": "0"})
        await db["announcements"].update_one({"_id": ann_id}, {"$set": {"queued": True}})
        await redis.publish(PUBSUB_LIVE, json.dumps({"type": "announcement", "id": str(ann_id)}))
        return True
    except Exception:
        log.exception("Redis unavailable; %s stays pending in MongoDB for requeue", ann_id)
        return False


async def requeue_pending(db, redis, limit: int = 500) -> int:
    """Re-enqueue announcements that were stored but never queued (e.g. Redis outage)."""
    n = 0
    async for d in db["announcements"].find({"status": "pending", "queued": {"$ne": True}}, {"_id": 1}).limit(limit):
        if await _enqueue(db, redis, d["_id"]):
            n += 1
    return n
