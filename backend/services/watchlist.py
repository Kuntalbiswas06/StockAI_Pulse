"""Watchlist matching shared by the API and the notification engine."""
import re
from typing import Any

_WS = re.compile(r"[^a-z0-9 ]+")


def norm(s: str | None) -> str:
    return " ".join(_WS.sub(" ", (s or "").lower()).split())


def exchange_group(exchange: str) -> str:
    return "US" if exchange in ("NYSE", "NASDAQ", "SEC") else exchange


def match_watchlist(ann: dict[str, Any], entries: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Return the watchlist entry matching this announcement, if any."""
    ticker = (ann.get("ticker") or "").upper()
    code = (ann.get("security_code") or "").upper()
    company = norm(ann.get("company"))
    grp = exchange_group(ann.get("exchange", ""))
    for e in entries:
        sym = (e.get("symbol") or "").upper()
        if sym and e.get("exchange") == grp and sym in (ticker, code):
            return e
    for e in entries:  # alias / name match (lets an NSE watch entry also catch the same company on BSE)
        for alias in [e.get("name"), *(e.get("aliases") or [])]:
            a = norm(alias)
            if len(a) >= 5 and company and (a == company or a in company):
                return e
    return None


def watchlist_query(entries: list[dict[str, Any]]) -> dict[str, Any]:
    """MongoDB filter selecting announcements that belong to watchlisted companies."""
    ors: list[dict[str, Any]] = []
    for e in entries:
        sym = (e.get("symbol") or "").upper()
        if not sym:
            continue
        if e["exchange"] == "US":
            ors.append({"ticker": sym, "market": "US"})
        elif e["exchange"] == "BSE":
            ors.append({"security_code": sym})
        else:
            ors.append({"ticker": sym, "exchange": "NSE"})
        for alias in [e.get("name"), *(e.get("aliases") or [])]:
            if alias and len(alias.strip()) >= 5:
                ors.append({"company": {"$regex": re.escape(alias.strip()), "$options": "i"}})
    return {"$or": ors} if ors else {"_id": None}
