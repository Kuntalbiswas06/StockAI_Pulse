"""BSE India corporate announcements collector. BEST-EFFORT adapter (see docs/DATA_SOURCES.md).

BSE sells its official corporate-data feed commercially; free access is limited to the JSON endpoint behind the
public announcements page. We poll it politely and report health honestly.
"""
import logging
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import httpx

from collectors.base_collector import BaseCollector, CollectorError
from config.settings import get_settings
from models.announcement import RawAnnouncement
from utils.timeutil import parse_local, utcnow

log = logging.getLogger(__name__)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Referer": "https://www.bseindia.com/",
    "Origin": "https://www.bseindia.com",
}
ATTACH_BASE = "https://www.bseindia.com/xml-data/corpfiling/AttachLive/"


def parse_bse_dt(value: str | None):
    if not value:
        return None
    try:
        return parse_local(datetime.fromisoformat(value.split(".")[0]), "Asia/Kolkata")
    except ValueError:
        return None


class BSECollector(BaseCollector):
    name = "bse"
    max_rps = 0.5

    def __init__(self, db, redis, http: httpx.AsyncClient | None = None):
        s = get_settings()
        self.poll_seconds = s.bse_poll_seconds
        self.base = s.bse_api_base_url.rstrip("/")
        super().__init__(db, redis, http or httpx.AsyncClient(timeout=20, headers=HEADERS, follow_redirects=True))

    def parse(self, payload: dict) -> list[RawAnnouncement]:
        out: list[RawAnnouncement] = []
        for r in payload.get("Table", []) or []:
            code = str(r.get("SCRIP_CD") or "").strip()
            name = (r.get("SLONGNAME") or "").strip() or None
            headline = (r.get("HEADLINE") or r.get("NEWSSUB") or "").strip()
            if not code or not headline:
                continue
            att = (r.get("ATTACHMENTNAME") or "").strip()
            docs = [ATTACH_BASE + att] if att else []
            news_id = str(r.get("NEWSID") or "") or f"{code}|{r.get('NEWS_DT')}|{headline}"[:200]
            out.append(RawAnnouncement(
                source="bse", source_id=news_id, market="IN", exchange="BSE", company=name, ticker=code,
                security_code=code, category=(r.get("CATEGORYNAME") or r.get("SUBCATNAME") or None),
                headline=f"{name or code}: {headline}", body_text=(r.get("MORE") or None),
                url=docs[0] if docs else r.get("NSURL") or "https://www.bseindia.com/corporates/ann.html",
                document_urls=docs, published_at=parse_bse_dt(r.get("DissemDT") or r.get("NEWS_DT")), raw=r,
            ))
        return out

    async def fetch(self) -> list[RawAnnouncement]:
        today = utcnow().astimezone(ZoneInfo("Asia/Kolkata")).date()
        params = {
            "pageno": 1, "strCat": "-1", "strPrevDate": (today - timedelta(days=1)).strftime("%Y%m%d"),
            "strScrip": "", "strSearch": "P", "strToDate": today.strftime("%Y%m%d"), "strType": "C", "subcategory": "-1",
        }
        r = await self.get(self.base + "/BseIndiaAPI/api/AnnSubCategoryGetData/w", params=params)
        try:
            payload = r.json()
        except ValueError as exc:
            raise CollectorError("BSE returned non-JSON (blocked or endpoint changed)") from exc
        items = self.parse(payload)
        if not items and payload.get("Table"):
            raise CollectorError("BSE payload had rows but none parsed (format changed?)")
        return items
