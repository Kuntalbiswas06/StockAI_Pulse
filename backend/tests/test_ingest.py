from datetime import datetime, timezone

from database.redis_client import STREAM_ANALYSIS
from models.announcement import RawAnnouncement
from services.ingest import IngestResult, ingest, requeue_pending


def ann(source="nse", sid="1", headline="KAYNES: Receipt of Order", ticker="KAYNES", url=None, family_exchange="NSE"):
    return RawAnnouncement(source=source, source_id=sid, market="IN", exchange=family_exchange, company="Kaynes Technology",
                           ticker=ticker, headline=headline, url=url,
                           published_at=datetime(2026, 11, 26, 5, 0, tzinfo=timezone.utc))


async def test_new_then_same_source_duplicate(db, redis):
    r1, _ = await ingest(db, redis, ann())
    r2, _ = await ingest(db, redis, ann())
    assert (r1, r2) == (IngestResult.NEW, IngestResult.DUPLICATE)
    assert await db["announcements"].count_documents({}) == 1
    assert await redis.xlen(STREAM_ANALYSIS) == 1          # queued exactly once


async def test_cross_source_same_content_links_to_one_event(db, redis):
    await ingest(db, redis, ann("nse", "n1"))
    res, _ = await ingest(db, redis, ann("bse", "b1", family_exchange="BSE"))
    assert res == IngestResult.LINKED
    ev = await db["events"].find_one({})
    assert {s["source"] for s in ev["sources"]} == {"nse", "bse"}
    assert await redis.xlen(STREAM_ANALYSIS) == 1          # no second analysis / notification


async def test_cross_source_fuzzy_headline_links(db, redis):
    await ingest(db, redis, ann("nse", "n1", headline="Kaynes Technology: Receipt of order worth Rs 500 crore"))
    res, _ = await ingest(db, redis, ann("bse", "b1", headline="Kaynes Technology receipt of order worth Rs 500 crore", family_exchange="BSE"))
    assert res == IngestResult.LINKED


async def test_different_events_same_company_not_linked(db, redis):
    await ingest(db, redis, ann("nse", "n1", headline="KAYNES: Receipt of Order"))
    res, _ = await ingest(db, redis, ann("bse", "b2", headline="KAYNES: Board Meeting Intimation dividend", family_exchange="BSE"))
    assert res == IngestResult.NEW


async def test_redis_outage_keeps_announcement_and_requeues(db, redis, monkeypatch):
    async def boom(*a, **k): raise ConnectionError("redis down")
    monkeypatch.setattr(redis, "xadd", boom)
    res, _ = await ingest(db, redis, ann())
    assert res == IngestResult.NEW
    d = await db["announcements"].find_one({})
    assert d["status"] == "pending" and not d.get("queued")      # nothing lost
    monkeypatch.undo()
    assert await requeue_pending(db, redis) == 1
