"""Common collector interface: polling loop, backoff, rate limiting, health reporting."""
import asyncio
import logging
import random
from abc import ABC, abstractmethod

import httpx

from models.announcement import RawAnnouncement
from services.ingest import IngestResult, ingest
from utils.ratelimit import RateLimiter
from utils.timeutil import utcnow

log = logging.getLogger(__name__)


class CollectorError(Exception):
    """Source-level failure (blocked, changed format, rate-limited)."""


class BaseCollector(ABC):
    name: str = "base"
    poll_seconds: int = 60
    max_rps: float = 1.0
    request_timeout: float = 20.0
    max_backoff_seconds: int = 900

    def __init__(self, db, redis, http: httpx.AsyncClient | None = None):
        self.db, self.redis = db, redis
        self.http = http or httpx.AsyncClient(timeout=self.request_timeout, follow_redirects=True)
        self.limiter = RateLimiter(self.max_rps)
        self._stop = asyncio.Event()
        self._failures = 0

    # ---- to implement -------------------------------------------------
    @abstractmethod
    async def fetch(self) -> list[RawAnnouncement]:
        """Return recent announcements from the source (newest data; dedupe happens downstream)."""

    # ---- helpers -------------------------------------------------------
    async def get(self, url: str, **kw) -> httpx.Response:
        """Rate-limited GET. Raises CollectorError on 403/429/5xx so backoff + health kick in."""
        await self.limiter.wait()
        try:
            r = await self.http.get(url, **kw)
        except httpx.HTTPError as exc:
            raise CollectorError(f"{type(exc).__name__}: {exc}") from exc
        if r.status_code in (403, 429) or r.status_code >= 500:
            retry_after = r.headers.get("Retry-After")
            raise CollectorError(f"HTTP {r.status_code} from {r.url.host}" + (f" (retry-after {retry_after})" if retry_after else ""))
        r.raise_for_status()
        return r

    async def _apply_runtime(self) -> bool:
        """Pick up Settings-page changes (enable/disable, poll interval) without a restart. Returns enabled."""
        from services.runtime_config import get_runtime
        try:
            cfg = (await get_runtime(self.db))["collectors"]
        except Exception:
            return True                      # settings unreadable: keep running with current values
        key = self.name.split(":")[0]
        self.poll_seconds = int(cfg.get(f"{key}_poll_seconds", self.poll_seconds))
        return bool(cfg.get(f"{key}_enabled", True))

    # ---- one polling cycle --------------------------------------------
    async def run_once(self) -> dict:
        stats = {"fetched": 0, "new": 0, "duplicate": 0, "linked": 0, "invalid": 0}
        items = await self.fetch()
        stats["fetched"] = len(items)
        for ann in items:
            res, _ = await ingest(self.db, self.redis, ann)
            stats[res.value if isinstance(res, IngestResult) else "invalid"] += 1
        return stats

    async def _record_success(self, stats: dict) -> None:
        self._failures = 0
        await self.db["source_health"].update_one(
            {"source": self.name},
            {"$set": {"status": "healthy", "last_success_at": utcnow(), "consecutive_failures": 0,
                      "last_error": None, "last_stats": stats, "poll_seconds": self.poll_seconds}},
            upsert=True,
        )

    async def _record_failure(self, exc: Exception) -> None:
        self._failures += 1
        await self.db["source_health"].update_one(
            {"source": self.name},
            {"$set": {"status": "degraded" if self._failures < 5 else "down", "last_error_at": utcnow(),
                      "last_error": f"{type(exc).__name__}: {exc}"[:500],
                      "consecutive_failures": self._failures, "poll_seconds": self.poll_seconds}},
            upsert=True,
        )

    def backoff_seconds(self) -> float:
        if self._failures == 0:
            return float(self.poll_seconds)
        base = min(self.max_backoff_seconds, self.poll_seconds * (2 ** (self._failures - 1)))
        return base * random.uniform(0.8, 1.2)

    async def run_forever(self) -> None:
        log.info("collector %s started (poll=%ss)", self.name, self.poll_seconds)
        while not self._stop.is_set():
            try:
                if not await self._apply_runtime():
                    await self.db["source_health"].update_one({"source": self.name}, {"$set": {"status": "disabled", "last_error": None}}, upsert=True)
                    await asyncio.wait_for(self._stop.wait(), timeout=30)
                    continue
                stats = await self.run_once()
                await self._record_success(stats)
                if stats["new"] or stats["linked"]:
                    log.info("%s: %s", self.name, stats)
            except asyncio.TimeoutError:
                continue
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # never let one source kill the loop; never drop silently
                log.error("collector %s failed (%d consecutive): %s", self.name, self._failures + 1, exc)
                try:
                    await self._record_failure(exc)
                except Exception:
                    log.exception("could not record failure for %s", self.name)
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=self.backoff_seconds())
            except asyncio.TimeoutError:
                pass
        await self.http.aclose()
        log.info("collector %s stopped", self.name)

    def stop(self) -> None:
        self._stop.set()
