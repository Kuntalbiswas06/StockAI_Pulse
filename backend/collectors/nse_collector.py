"""NSE India corporate announcements collector. BEST-EFFORT adapter.

NSE has no public official announcements API. This adapter reads the same JSON endpoint the NSE website
uses, after the cookie-priming step the site requires. It is deliberately slow (default 60 s), honours
403/429 with exponential backoff, and reports honest health. Field names are read defensively because the
endpoint is undocumented. Verify on your machine with scripts/verify_sources.py (see docs/DATA_SOURCES.md).
"""
import logging
from datetime import datetime

import httpx

from collectors.base_collector import BaseCollector, CollectorError
from config.settings import get_settings
from models.announcement import RawAnnouncement
from utils.timeutil import parse_local

log = logging.getLogger(__name__)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://www.nseindia.com/companies-listing/corporate-filings-announcements",
}
_DT_FORMATS = ("%d-%b-%Y %H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%d-%b-%Y")


def parse_ist(value: str | None):
    """Parse an NSE timestamp (IST, no offset in payload). Returns UTC datetime or None; never guesses."""
    if not value:
        return None
    value = value.strip().split(".")[0]
    for fmt in _DT_FORMATS:
        try:
            return parse_local(datetime.strptime(value, fmt), "Asia/Kolkata")
        except ValueError:
            continue
    return None


class NSECollector(BaseCollector):
    name = "nse"
    max_rps = 0.5

    def __init__(self, db, redis, http: httpx.AsyncClient | None = None):
        s = get_settings()
        self.poll_seconds = s.nse_poll_seconds
        self.base = s.nse_base_url.rstrip("/")
        HEADERS["Referer"] = f"{self.base}/companies-listing/corporate-filings-announcements"
        super().__init__(db, redis, http or httpx.AsyncClient(timeout=20, headers=HEADERS, follow_redirects=True, http2=False))
        self._primed = False

    async def _prime(self) -> None:
        await self.get(self.base + "/")          # sets the session cookies the API requires
        self._primed = True

    def parse(self, payload) -> list[RawAnnouncement]:
        rows = payload if isinstance(payload, list) else payload.get("data", []) if isinstance(payload, dict) else []
        out: list[RawAnnouncement] = []
        for r in rows:
            symbol = (r.get("symbol") or "").strip().upper() or None
            desc = (r.get("desc") or r.get("subject") or "").strip()
            text = (r.get("attchmntText") or r.get("details") or "").strip()
            att = (r.get("attchmntFile") or "").strip()
            stamp = r.get("an_dt") or r.get("exchdisstime") or r.get("sort_date") or r.get("dt")
            published = parse_ist(stamp)
            sid = str(r.get("seq_id") or r.get("seqId") or "") or f"{symbol}|{stamp}|{att}|{desc}"[:200]
            headline = desc or text[:200]
            if not headline or not symbol:
                continue
            docs = [att] if att.startswith("http") else []
            out.append(RawAnnouncement(
                source="nse", source_id=sid, market="IN", exchange="NSE",
                company=(r.get("sm_name") or r.get("companyName") or symbol), ticker=symbol,
                category=desc or None, headline=f"{symbol}: {headline}", body_text=text or None,
                url=att or f"{self.base}/companies-listing/corporate-filings-announcements?symbol={symbol}",
                document_urls=docs, published_at=published, raw=r,
            ))
        return out

    async def fetch(self) -> list[RawAnnouncement]:
        if not self._primed:
            await self._prime()
        try:
            r = await self.get(self.base + "/api/corporate-announcements", params={"index": "equities"})
        except CollectorError:
            self._primed = False            # cookies may have expired; re-prime on next cycle
            raise
        try:
            payload = r.json()
        except ValueError as exc:
            self._primed = False
            raise CollectorError("NSE returned non-JSON (blocked or endpoint changed)") from exc
        items = self.parse(payload)
        if not items and payload:
            raise CollectorError("NSE payload parsed to zero announcements (format changed?)")
        return items
