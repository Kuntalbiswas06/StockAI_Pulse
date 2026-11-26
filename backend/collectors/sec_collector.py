"""SEC EDGAR collector (official).

Uses the official EDGAR "current events" Atom feeds per form type and the official
company_tickers_exchange.json to (a) map CIK -> ticker/exchange and (b) keep only NYSE/Nasdaq-listed issuers.
Complies with SEC fair access: declared User-Agent, <= SEC_MAX_RPS (default 5, SEC limit is 10).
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

FEED_URL = "https://www.sec.gov/cgi-bin/browse-edgar"
TICKERS_URL = "https://www.sec.gov/files/company_tickers_exchange.json"
# form type (as used in the feed filter) -> human category
FORMS = {
    "8-K": "8-K Material Event",
    "10-K": "10-K Annual Report",
    "10-Q": "10-Q Quarterly Report",
    "SC 13D": "13D Significant Ownership",
    "SC 13G": "13G Beneficial Ownership",
    "SCHEDULE 13D": "13D Significant Ownership",
    "SCHEDULE 13G": "13G Beneficial Ownership",
    "4": "Form 4 Insider Transaction",
    "S-1": "S-1 Registration Statement",
    "DEF 14A": "DEF 14A Proxy Statement",
}
FEED_FORMS = ["8-K", "10-K", "10-Q", "SC 13D", "SC 13G", "4", "S-1", "DEF 14A"]
_TITLE = re.compile(r"^(?P<form>.+?)\s+-\s+(?P<name>.+?)\s+\((?P<cik>\d{10})\)\s+\((?P<role>[^)]+)\)\s*$")
_ACC = re.compile(r"accession-number=(\d{10}-\d{2}-\d{6})|AccNo:\s*(\d{10}-\d{2}-\d{6})|(\d{10}-\d{2}-\d{6})")
_EXCHANGES = {"NYSE": "NYSE", "NASDAQ": "NASDAQ", "NYSE AMERICAN": "NYSE", "NYSE ARCA": "NYSE", "NYSE MKT": "NYSE"}


class SECCollector(BaseCollector):
    name = "sec"

    def __init__(self, db, redis, http: httpx.AsyncClient | None = None):
        s = get_settings()
        self.poll_seconds = s.sec_poll_seconds
        self.max_rps = s.sec_max_rps
        headers = {"User-Agent": s.sec_user_agent, "Accept-Encoding": "gzip, deflate"}
        super().__init__(db, redis, http or httpx.AsyncClient(timeout=20, headers=headers, follow_redirects=True))
        self._tickers: dict[str, tuple[str, str, str]] = {}   # cik(10) -> (ticker, name, exchange)
        self._tickers_loaded: datetime | None = None

    async def _load_tickers(self) -> None:
        now = datetime.now(timezone.utc)
        if self._tickers and self._tickers_loaded and (now - self._tickers_loaded).total_seconds() < 86400:
            return
        r = await self.get(TICKERS_URL)
        payload = r.json()
        fields = payload["fields"]
        ix = {f: i for i, f in enumerate(fields)}
        out = {}
        for row in payload["data"]:
            exch = _EXCHANGES.get(str(row[ix["exchange"]]).upper())
            if exch:
                out[str(row[ix["cik"]]).zfill(10)] = (row[ix["ticker"]], row[ix["name"]], exch)
        if not out:
            raise CollectorError("company_tickers_exchange.json parsed but contained no NYSE/Nasdaq rows (format changed?)")
        self._tickers, self._tickers_loaded = out, now

    def parse_feed(self, xml: str, form_type: str) -> list[RawAnnouncement]:
        feed = feedparser.parse(xml)
        out: list[RawAnnouncement] = []
        for e in feed.entries:
            m = _TITLE.match(e.get("title", ""))
            if not m:
                continue
            cik = m["cik"]
            listed = self._tickers.get(cik)
            if not listed:
                continue  # not a NYSE/Nasdaq issuer (or a filer-agent/individual entry)
            ticker, name, exch = listed
            acc_m = _ACC.search(e.get("id", "") + " " + e.get("summary", ""))
            acc = next((g for g in acc_m.groups() if g), None) if acc_m else None
            if not acc:
                continue
            published = None
            if e.get("updated_parsed"):  # feedparser normalises to UTC struct_time
                published = datetime.fromtimestamp(calendar.timegm(e.updated_parsed), tz=timezone.utc)
            role = m["role"].lower()
            # Form 4 appears twice (issuer + reporting owner); keep the issuer entry only.
            if form_type == "4" and "issuer" not in role:
                continue
            category = FORMS.get(form_type, form_type)
            out.append(RawAnnouncement(
                source="sec", source_id=acc, market="US", exchange=exch, company=name, ticker=ticker,
                cik=cik, category=category, headline=f"{name} ({ticker}) filed {m['form'].strip()}",
                body_text=re.sub(r"<[^>]+>", " ", e.get("summary", "")).strip() or None,
                url=e.get("link"), published_at=published,
                raw={"title": e.get("title"), "accession": acc, "form": m["form"].strip(), "role": m["role"]},
            ))
        return out

    async def fetch(self) -> list[RawAnnouncement]:
        await self._load_tickers()
        items: list[RawAnnouncement] = []
        errors = 0
        for form in FEED_FORMS:
            try:
                r = await self.get(FEED_URL, params={"action": "getcurrent", "type": form, "count": "100",
                                                     "output": "atom", "owner": "include"})
                items.extend(self.parse_feed(r.text, form))
            except CollectorError as exc:
                errors += 1
                log.warning("sec feed %s failed: %s", form, exc)
        if errors == len(FEED_FORMS):
            raise CollectorError("all SEC feeds failed")
        return items
