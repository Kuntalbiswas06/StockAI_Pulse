"""news-collector service: runs all collectors concurrently with graceful shutdown."""
import asyncio
import logging
import signal

from collectors.bse_collector import BSECollector
from collectors.nse_collector import NSECollector
from collectors.rss_collector import RSSCollector
from collectors.sec_collector import SECCollector
from config.settings import get_settings
from database.mongo import close_client, ensure_indexes, get_db
from database.redis_client import close_redis, get_redis
from services.ingest import requeue_pending
from utils.logging import setup_logging

log = logging.getLogger("stockpulse.collector")


async def wait_for_infra(db, redis, attempts: int = 30) -> None:
    for i in range(attempts):
        try:
            await db.command("ping")
            await redis.ping()
            return
        except Exception as exc:
            log.warning("waiting for MongoDB/Redis (%d/%d): %s", i + 1, attempts, exc)
            await asyncio.sleep(2)
    raise RuntimeError("MongoDB/Redis not reachable")


async def main() -> None:
    setup_logging(get_settings().log_level)
    db, redis = get_db(), get_redis()
    await wait_for_infra(db, redis)
    await ensure_indexes(db)
    log.info("requeued %d pending announcements", await requeue_pending(db, redis))

    collectors = [SECCollector(db, redis), NSECollector(db, redis), BSECollector(db, redis), RSSCollector(db, redis)]
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, lambda: [c.stop() for c in collectors])

    tasks = [asyncio.create_task(c.run_forever(), name=c.name) for c in collectors]
    await asyncio.gather(*tasks)
    await close_client()
    await close_redis()


if __name__ == "__main__":
    asyncio.run(main())
