"""notification-worker: consumes the notify stream; retries failures; releases quiet-hour deferrals;
sends the daily digest; runs data-retention housekeeping."""
import asyncio
import logging
import os
import signal
import socket
from datetime import timedelta
from zoneinfo import ZoneInfo

import httpx
from bson import ObjectId

from config.settings import get_settings
from database.mongo import close_client, ensure_indexes, get_db
from database.redis_client import GROUP_NOTIFY, STREAM_NOTIFY, close_redis, get_redis
from notifications.notification_manager import NotificationManager
from services.runtime_config import get_runtime
from utils.logging import setup_logging
from utils.timeutil import utcnow
from workers.ai_worker import ensure_group

log = logging.getLogger("stockpulse.notify")


class NotificationWorker:
    def __init__(self, db, redis, http: httpx.AsyncClient | None = None):
        self.db, self.redis = db, redis
        self.http = http or httpx.AsyncClient(timeout=20)
        self.mgr = NotificationManager(db, redis, self.http)
        self.consumer = f"notify-{socket.gethostname()}-{os.getpid()}"
        self._stop = asyncio.Event()

    def stop(self) -> None:
        self._stop.set()

    async def handle(self, fields: dict) -> None:
        await self.mgr.process(ObjectId(fields["announcement_id"]))

    async def housekeeping(self) -> None:
        """Runs about once a minute."""
        await self.mgr.retry_due()
        rt = await get_runtime(self.db)
        ds = rt["notifications"]["daily_summary"]
        if ds.get("enabled"):
            tz = ZoneInfo(rt["timezone"])
            local = utcnow().astimezone(tz)
            today = local.strftime("%Y-%m-%d")
            state = (await self.db["settings"].find_one({"key": "digest_state"}) or {}).get("value", {})
            if local.strftime("%H:%M") >= ds.get("time", "08:30") and state.get("last_date") != today:
                await self.db["settings"].update_one({"key": "digest_state"}, {"$set": {"value": {"last_date": today}}}, upsert=True)
                log.info("daily summary: %s", await self.mgr.send_daily_summary())
        # retention: once a day drop announcements/analyses older than the configured window
        days = int(rt.get("retention_days") or 0)
        if days > 0 and await self.redis.set("sp:retention:lock", "1", nx=True, ex=86400):
            cutoff = utcnow() - timedelta(days=days)
            old = [d["_id"] async for d in self.db["announcements"].find({"detected_at": {"$lt": cutoff}}, {"_id": 1}).limit(5000)]
            if old:
                await self.db["analyses"].delete_many({"announcement_id": {"$in": old}})
                await self.db["announcements"].delete_many({"_id": {"$in": old}})
                log.info("retention: removed %d announcements older than %d days", len(old), days)

    async def run(self) -> None:
        await ensure_group(self.redis, STREAM_NOTIFY, GROUP_NOTIFY)
        log.info("notification-worker started")
        last_hk = 0.0
        while not self._stop.is_set():
            try:
                res = await self.redis.xautoclaim(STREAM_NOTIFY, GROUP_NOTIFY, self.consumer, min_idle_time=60_000, start_id="0-0", count=5)
                msgs = [(m, f) for m, f in (res[1] if res else []) if f]
                if not msgs:
                    r = await self.redis.xreadgroup(GROUP_NOTIFY, self.consumer, {STREAM_NOTIFY: ">"}, count=5, block=3000)
                    msgs = [(m, f) for _, items in (r or []) for m, f in items]
                for mid, fields in msgs:
                    try:
                        await self.handle(fields)
                    except Exception:
                        log.exception("notification handling failed for %s", fields)
                    await self.redis.xack(STREAM_NOTIFY, GROUP_NOTIFY, mid)
                now = asyncio.get_running_loop().time()
                if now - last_hk >= 60:
                    last_hk = now
                    await self.housekeeping()
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("notification loop error; retrying in 5s")
                try:
                    await asyncio.wait_for(self._stop.wait(), timeout=5)
                except asyncio.TimeoutError:
                    pass
        await self.http.aclose()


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
    w = NotificationWorker(db, redis)
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, w.stop)
    await w.run()
    await close_client(); await close_redis()


if __name__ == "__main__":
    asyncio.run(main())
