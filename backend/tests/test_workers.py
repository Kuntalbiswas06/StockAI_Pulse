import httpx
import pytest

from ai.ollama_client import OllamaUnavailable
from database.redis_client import GROUP_ANALYSIS, STREAM_ANALYSIS, STREAM_DEAD, STREAM_NOTIFY
from services.ingest import ingest
from tests.conftest import GOOD_AI, FakeOllama, make_raw
from workers.ai_worker import AIWorker, ensure_group


def worker(db, redis, responses, **kw):
    fake = FakeOllama(responses)
    w = AIWorker(db, redis, httpx.AsyncClient(), retry_idle_ms=0, client_factory=lambda cfg: fake, **kw)
    return w, fake


async def drain(w, redis, rounds=8):
    """Mimic AIWorker.run() for a bounded number of iterations (no blocking sleeps)."""
    results = []
    for _ in range(rounds):
        res = await redis.xautoclaim(STREAM_ANALYSIS, GROUP_ANALYSIS, w.consumer, min_idle_time=0, start_id="0-0", count=1)
        msgs = [(m, f) for m, f in res[1] if f]
        if not msgs:
            r = await redis.xreadgroup(GROUP_ANALYSIS, w.consumer, {STREAM_ANALYSIS: ">"}, count=1)
            msgs = [(m, f) for _, items in (r or []) for m, f in items]
        if not msgs:
            break
        for mid, f in msgs:
            out = await w.handle(mid, f)
            results.append(out)
            if out in ("done", "skipped", "dead"):
                await redis.xack(STREAM_ANALYSIS, GROUP_ANALYSIS, mid)
    return results


async def test_success_stores_analysis_denormalises_and_notifies(db, redis):
    _, ann_id = await ingest(db, redis, make_raw())
    w, _ = worker(db, redis, [GOOD_AI])
    await ensure_group(redis, STREAM_ANALYSIS, GROUP_ANALYSIS)
    assert await drain(w, redis) == ["done"]
    a = await db["announcements"].find_one({"_id": ann_id})
    assert a["status"] == "analysed" and a["ai_importance"] == "HIGH" and a["processed_at"]
    assert (await db["analyses"].find_one({"announcement_id": ann_id}))["five_questions"]["disclaimer"]
    assert await redis.xlen(STREAM_NOTIFY) == 1


async def test_ollama_down_keeps_message_and_news_collection_unaffected(db, redis):
    _, ann_id = await ingest(db, redis, make_raw())
    w, _ = worker(db, redis, [OllamaUnavailable("down")] * 3 + [GOOD_AI])
    await ensure_group(redis, STREAM_ANALYSIS, GROUP_ANALYSIS)
    r = await drain(w, redis, rounds=2)
    assert r == ["ollama_down", "ollama_down"]
    a = await db["announcements"].find_one({"_id": ann_id})
    assert a["status"] == "pending" and "Ollama unavailable" in a["analysis_error"]     # preserved, not dropped
    assert await db["analyses"].count_documents({}) == 0
    await ingest(db, redis, make_raw(source_id="2", headline="KAYNES: another announcement"))      # collection keeps working
    r = await drain(w, redis, rounds=6)
    assert "done" in r                                                                      # recovers once Ollama is back
    assert (await db["announcements"].find_one({"_id": ann_id}))["status"] == "analysed"


async def test_critical_keyword_alert_sent_even_when_ai_is_down(db, redis):
    _, ann_id = await ingest(db, redis, make_raw(source_id="9", headline="KAYNES: company files for Chapter 11 bankruptcy"))
    w, _ = worker(db, redis, [OllamaUnavailable("down")] * 4)
    await ensure_group(redis, STREAM_ANALYSIS, GROUP_ANALYSIS)
    await drain(w, redis, rounds=3)
    assert await redis.xlen(STREAM_NOTIFY) == 1          # only once, not per retry


async def test_invalid_json_dead_letters_after_max_deliveries(db, redis):
    _, ann_id = await ingest(db, redis, make_raw())
    w, _ = worker(db, redis, [{"bad": True}] * 40)
    await ensure_group(redis, STREAM_ANALYSIS, GROUP_ANALYSIS)
    results = await drain(w, redis, rounds=10)
    assert results.count("retry") == 3 and results[-1] == "dead"
    assert await redis.xlen(STREAM_DEAD) == 1 and await db["dead_letters"].count_documents({}) == 1
    assert (await db["announcements"].find_one({"_id": ann_id}))["status"] == "analysis_failed"


async def test_crashed_consumer_message_is_reclaimed(db, redis):
    _, ann_id = await ingest(db, redis, make_raw())
    await ensure_group(redis, STREAM_ANALYSIS, GROUP_ANALYSIS)
    await redis.xreadgroup(GROUP_ANALYSIS, "dead-worker", {STREAM_ANALYSIS: ">"}, count=1)      # read, never acked (crash)
    w, _ = worker(db, redis, [GOOD_AI], consumer="new-worker")
    assert await drain(w, redis) == ["done"]
    assert (await redis.xpending(STREAM_ANALYSIS, GROUP_ANALYSIS))["pending"] == 0


async def test_already_analysed_is_skipped(db, redis):
    _, ann_id = await ingest(db, redis, make_raw())
    await db["analyses"].insert_one({"announcement_id": ann_id})
    w, fake = worker(db, redis, [GOOD_AI])
    await ensure_group(redis, STREAM_ANALYSIS, GROUP_ANALYSIS)
    assert await drain(w, redis) == ["skipped"] and fake.calls == []
