"""ai-worker: consumes the analysis stream, runs Ollama, stores results, hands off to notifications.

Independent from collection: a slow or dead model only grows the queue. Delivery guarantees:
- at-least-once (Redis Streams consumer group + pending-entry reclaim after crashes)
- Ollama down  -> message stays queued, exponential backoff, never dropped, never counted as a failure
- invalid JSON -> retried up to MAX_DELIVERIES, then dead-lettered (stored + visible in the dashboard)
"""
import asyncio
import json
import logging
import os
import signal
import socket

import httpx
from bson import ObjectId
from redis.exceptions import ResponseError

from ai.analyzer import AnalysisFailed, Analyzer
from ai.event_classifier import classify_event
from ai.ollama_client import OllamaClient, OllamaConfig, OllamaUnavailable
from config.settings import get_settings
from database.mongo import close_client, ensure_indexes, get_db
from database.redis_client import (GROUP_ANALYSIS, GROUP_NOTIFY, PUBSUB_LIVE, STREAM_ANALYSIS, STREAM_DEAD, STREAM_NOTIFY,
                                   close_redis, get_redis)
from services.runtime_config import get_runtime
from utils.logging import setup_logging
from utils.timeutil import utcnow

log = logging.getLogger("stockpulse.ai")
MAX_DELIVERIES = 4


async def ensure_group(redis, stream: str, group: str) -> None:
    try:
        await redis.xgroup_create(stream, group, id="0", mkstream=True)
    except ResponseError as exc:
        if "BUSYGROUP" not in str(exc):
            raise


class AIWorker:
    def __init__(self, db, redis, http: httpx.AsyncClient | None = None, retry_idle_ms: int = 30_000, consumer: str | None = None, client_factory=None):
        self.db, self.redis = db, redis
        self.http = http or httpx.AsyncClient(timeout=30, headers={"User-Agent": get_settings().sec_user_agent})
        self.retry_idle_ms = retry_idle_ms
        self.client_factory = client_factory     # tests inject a fake model client
        self.consumer = consumer or f"ai-{socket.gethostname()}-{os.getpid()}"
        self._stop = asyncio.Event()
        self._down_streak = 0

    def stop(self) -> None:
        self._stop.set()

    async def _client(self) -> tuple[OllamaClient, dict]:
        rt = await get_runtime(self.db)
        ai, s = rt["ai"], get_settings()
        cfg = OllamaConfig(base_url=s.ollama_base_url, model=ai["model"], temperature=float(ai["temperature"]),
                           num_ctx=int(ai["num_ctx"]), timeout=float(ai["timeout_seconds"]), num_gpu=int(ai["num_gpu"]),
                           max_retries=int(ai["max_retries"]))
        return (self.client_factory(cfg) if self.client_factory else OllamaClient(cfg)), ai

    async def _set_status(self, **kw) -> None:
        await self.db["source_health"].update_one({"source": "ai-worker"}, {"$set": {"updated_at": utcnow(), **kw}}, upsert=True)

    # ------------------------------------------------------------------
    async def handle(self, msg_id: str, fields: dict) -> str:
        """Process one queue message. Returns: done | skipped | dead | retry | ollama_down."""
        ann_id = ObjectId(fields["announcement_id"])
        ann = await self.db["announcements"].find_one({"_id": ann_id})
        if not ann:
            return "skipped"
        if await self.db["analyses"].count_documents({"announcement_id": ann_id}, limit=1):
            return "skipped"
        client, ai = await self._client()
        try:
            analyzer = Analyzer(client, self.http, get_settings().documents_dir, int(ai["max_doc_chars"]),
                                get_settings().max_pdf_mb, validation_retries=int(ai["max_retries"]))
            out = await analyzer.analyze(ann)
        except OllamaUnavailable as exc:
            await self._on_ollama_down(ann, str(exc))
            return "ollama_down"
        except AnalysisFailed as exc:
            return await self._on_failure(msg_id, ann, str(exc))
        except Exception as exc:  # unexpected bug/malformed data: treat like a failed attempt, never crash the loop
            log.exception("unexpected analysis error for %s", ann_id)
            return await self._on_failure(msg_id, ann, f"{type(exc).__name__}: {exc}")
        finally:
            await client.aclose()

        now = utcnow()
        doc = {"announcement_id": ann_id, "event_id": ann.get("event_id"), "ticker": ann.get("ticker"), "company": ann.get("company"),
               "market": ann["market"], "exchange": ann["exchange"], **out.analysis.model_dump(),
               "five_questions": out.five_questions, "meta": out.meta, "processed_at": now}
        await self.db["analyses"].update_one({"announcement_id": ann_id}, {"$set": doc}, upsert=True)
        a = out.analysis
        await self.db["announcements"].update_one({"_id": ann_id}, {"$set": {
            "status": "analysed", "processed_at": now, "analysis_error": None,
            # denormalised for fast filtering / sorting on the news terminal
            "ai_sentiment": a.sentiment, "ai_importance": a.importance, "ai_event_type": a.event_type,
            "ai_summary": a.summary, "ai_confidence": a.confidence, "ai_review": a.requires_human_review}})
        await self._enqueue_notify(ann_id)
        self._down_streak = 0
        await self._set_status(status="healthy", last_success_at=now, last_error=None, model=ai["model"])
        log.info("analysed %s %s -> %s/%s (%s ms)", ann.get("ticker"), ann["headline"][:50], out.analysis.importance,
                 out.analysis.sentiment, out.meta["latency_ms"])
        return "done"

    async def _enqueue_notify(self, ann_id) -> None:
        try:
            await self.redis.xadd(STREAM_NOTIFY, {"announcement_id": str(ann_id)})
            await self.redis.publish(PUBSUB_LIVE, json.dumps({"type": "analysis", "id": str(ann_id)}))
        except Exception:
            log.exception("could not enqueue notification for %s", ann_id)

    async def _on_ollama_down(self, ann: dict, err: str) -> None:
        self._down_streak += 1
        await self.db["announcements"].update_one({"_id": ann["_id"]}, {"$set": {"status": "pending", "analysis_error": f"Ollama unavailable: {err}"[:300]}})
        await self._set_status(status="down", last_error=err[:300], last_error_at=utcnow())
        # a keyword-CRITICAL event is still worth an alert even without AI (sent once)
        _, floor = classify_event(ann["headline"], ann.get("category"), ann.get("body_text"))
        if floor == "CRITICAL" and not ann.get("unanalysed_alert"):
            await self.db["announcements"].update_one({"_id": ann["_id"]}, {"$set": {"unanalysed_alert": True}})
            await self._enqueue_notify(ann["_id"])

    async def _on_failure(self, msg_id: str, ann: dict, err: str) -> str:
        pend = await self.redis.xpending_range(STREAM_ANALYSIS, GROUP_ANALYSIS, min=msg_id, max=msg_id, count=1)
        deliveries = pend[0]["times_delivered"] if pend else 1
        await self.db["announcements"].update_one({"_id": ann["_id"]}, {"$set": {"analysis_error": err[:300]}})
        if deliveries < MAX_DELIVERIES:
            log.warning("analysis failed for %s (delivery %d/%d): %s", ann["_id"], deliveries, MAX_DELIVERIES, err)
            return "retry"
        await self.redis.xadd(STREAM_DEAD, {"announcement_id": str(ann["_id"]), "error": err[:500]})
        await self.db["dead_letters"].insert_one({"announcement_id": ann["_id"], "headline": ann["headline"], "error": err[:500],
                                                  "created_at": utcnow(), "stage": "analysis"})
        await self.db["announcements"].update_one({"_id": ann["_id"]}, {"$set": {"status": "analysis_failed"}})
        await self._enqueue_notify(ann["_id"])    # watchlist/critical-keyword alerts still go out, flagged unanalysed
        log.error("dead-lettered %s after %d deliveries: %s", ann["_id"], deliveries, err)
        return "dead"

    # ------------------------------------------------------------------
    async def run(self) -> None:
        await ensure_group(self.redis, STREAM_ANALYSIS, GROUP_ANALYSIS)
        log.info("ai-worker %s started", self.consumer)
        while not self._stop.is_set():
            try:
                msgs = await self._next_messages()
                if not msgs:
                    continue
                for msg_id, fields in msgs:
                    result = await self.handle(msg_id, fields)
                    if result in ("done", "skipped", "dead"):
                        await self.redis.xack(STREAM_ANALYSIS, GROUP_ANALYSIS, msg_id)
                    elif result == "ollama_down":
                        delay = min(300, 15 * (2 ** min(self._down_streak, 5)))
                        log.warning("Ollama unavailable; queue paused %ss (collection continues)", delay)
                        await self._sleep(delay)
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("ai-worker loop error (Redis/Mongo hiccup?); retrying in 5s")
                await self._sleep(5)
        await self.http.aclose()
        log.info("ai-worker stopped")

    async def _next_messages(self):
        # 1) reclaim stale pending messages (crashed consumer / failed attempt awaiting retry)
        res = await self.redis.xautoclaim(STREAM_ANALYSIS, GROUP_ANALYSIS, self.consumer, min_idle_time=self.retry_idle_ms, start_id="0-0", count=1)
        claimed = res[1] if res else []
        if claimed:
            return [(m, f) for m, f in claimed if f]
        # 2) new messages
        r = await self.redis.xreadgroup(GROUP_ANALYSIS, self.consumer, {STREAM_ANALYSIS: ">"}, count=1, block=3000)
        return [(m, f) for _, items in (r or []) for m, f in items]

    async def _sleep(self, seconds: float) -> None:
        try:
            await asyncio.wait_for(self._stop.wait(), timeout=seconds)
        except asyncio.TimeoutError:
            pass


async def main() -> None:
    setup_logging(get_settings().log_level)
    db, redis = get_db(), get_redis()
    for i in range(30):
        try:
            await db.command("ping"); await redis.ping(); break
        except Exception as exc:
            log.warning("waiting for MongoDB/Redis (%d/30): %s", i + 1, exc)
            await asyncio.sleep(2)
    await ensure_indexes(db)
    w = AIWorker(db, redis)
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, w.stop)
    await w.run()
    await close_client(); await close_redis()


if __name__ == "__main__":
    asyncio.run(main())
