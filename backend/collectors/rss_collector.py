"""RSS/Atom financial news collector. Stores headline + summary + link only (no full-article scraping).

Feeds are configurable in MongoDB `settings` (key "rss_sources") from the Settings page; DEFAULT_FEEDS are a
starting point. Publisher URLs change: a dead feed just shows up as an unhealthy source.
"""
import calendar
import logging
import re
from datetime import datetime, timezone

import feedparser
import httpx

from collectors.base_collector import BaseCollector, CollectorError
from config.settings import get_settings
from models.announcement import RawAnnouncement

log = logging.getLogger(__name__)

DEFAULT_FEEDS = [
    {"id": "economic-times-markets", "url": "https://economictimes.indiatimes.com/markets/stocks/rssfeeds/2146842.cms", "market": "IN", "enabled": True},
    {"id": "livemint-markets", "url": "https://www.livemint.com/rss/markets", "market": "IN", "enabled": True},
    {"id": "moneycontrol-business", "url": "https://www.moneycontrol.com/rss/business.xml", "market": "IN", "enabled": True},
    {"id": "business-standard-markets", "url": "https://www.business-standard.com/rss/markets-106.rss", "market": "IN", "enabled": True},
    {"id": "cnbc-top", "url": "https://www.cnbc.com/id/100003114/device/rss/rss.html", "market": "US", "enabled": True},
    {"id": "marketwatch-top", "url": "https://feeds.marketwatch.com/marketwatch/topstories/", "market": "US", "enabled": True},
]
_TAG = re.compile(r"<[^>]+>")


class RSSCollector(BaseCollector):
    name = "rss"
    max_rps = 1.0

    def __init__(self, db, redis, http: httpx.AsyncClient | None = None):
        self.poll_seconds = get_settings().rss_poll_seconds
        super().__init__(db, redis, http or httpx.AsyncClient(
            timeout=20, follow_redirects=True, headers={"User-Agent": "StockPulseAI/0.1 (personal RSS reader)"}))

    async def feeds(self) -> list[dict]:
        doc = await self.db["settings"].find_one({"key": "rss_sources"})
        return [f for f in (doc["value"] if doc else DEFAULT_FEEDS) if f.get("enabled", True)]

    def parse(self, xml: str, feed: dict) -> list[RawAnnouncement]:
        parsed = feedparser.parse(xml)
        out = []
        for e in parsed.entries:
            title, link = e.get("title"), e.get("link")
            if not title or not link:
                continue
            published = None
            if e.get("published_parsed"):
                published = datetime.fromtimestamp(calendar.timegm(e.published_parsed), tz=timezone.utc)
            summary = _TAG.sub(" ", e.get("summary", "")).strip() or None
            out.append(RawAnnouncement(
                source=f"rss:{feed['id']}", source_id=e.get("id") or link, market=feed.get("market", "GLOBAL"),
                exchange="NEWS", headline=title, body_text=summary, url=link, published_at=published,
                category="News", raw={"feed": feed["id"], "author": e.get("author")},
            ))
        return out

    async def fetch(self) -> list[RawAnnouncement]:
        items, errors, feeds = [], 0, await self.feeds()
        for feed in feeds:
            try:
                r = await self.get(feed["url"])
                items.extend(self.parse(r.text, feed))
            except (CollectorError, httpx.HTTPError) as exc:
                errors += 1
                log.warning("rss feed %s failed: %s", feed["id"], exc)
                await self.db["source_health"].update_one(
                    {"source": f"rss:{feed['id']}"},
                    {"$set": {"status": "degraded", "last_error": str(exc)[:300]}}, upsert=True)
        if feeds and errors == len(feeds):
            raise CollectorError("all RSS feeds failed")
        return items
