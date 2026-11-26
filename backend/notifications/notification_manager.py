"""Decides WHETHER to notify (rules, quiet hours, cooldown, dedup) and delivers on each channel."""
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import httpx

from ai.event_classifier import classify_event
from ai.schemas import IMPORTANCE_RANK
from ai.sentiment import sentiment_bucket
from notifications import templates
from notifications.email import EmailError, send_email
from notifications.telegram import TelegramError, send_telegram
from services.runtime_config import get_runtime, get_secret
from services.watchlist import match_watchlist
from utils.timeutil import utcnow

log = logging.getLogger(__name__)
MAX_ATTEMPTS = 3


@dataclass
class Decision:
    notify: bool
    reason: str
    priority: str = "normal"      # normal | watchlist
    bypass_cooldown: bool = False
    defer: bool = False           # quiet hours


def in_quiet_hours(now_utc: datetime, qh: dict, tz: str) -> bool:
    if not qh.get("enabled"):
        return False
    local = now_utc.astimezone(ZoneInfo(tz)).strftime("%H:%M")
    start, end = qh.get("start", "23:00"), qh.get("end", "07:00")
    return (start <= local < end) if start <= end else (local >= start or local < end)


def decide(ann: dict, analysis: dict | None, wl: dict | None, rules: dict, tz: str, now: datetime) -> Decision:
    importance = analysis["importance"] if analysis else None
    if analysis is None:                                   # AI unavailable: keyword rules only
        _, floor = classify_event(ann["headline"], ann.get("category"), ann.get("body_text"))
        importance = floor if floor in ("CRITICAL",) else None
        if not importance and not wl:
            return Decision(False, "AI analysis unavailable and no critical keyword match")
        importance = importance or "MEDIUM"
    bucket = sentiment_bucket(analysis["sentiment"]) if analysis else "neutral"
    critical = importance == "CRITICAL"

    wl_min = (wl or {}).get("min_importance")              # per-stock custom alert level
    if wl:
        wl_ok = (IMPORTANCE_RANK[importance] >= IMPORTANCE_RANK[wl_min]) if wl_min else rules["watchlist_all"]
    else:
        wl_ok = False
    imp_ok = IMPORTANCE_RANK[importance] >= IMPORTANCE_RANK[rules["min_importance"]]

    if not (wl_ok or imp_ok):
        return Decision(False, f"importance {importance} below threshold and not a qualifying watchlist item")
    if not critical:
        if bucket == "neutral" and not rules["notify_neutral"] and not wl_ok:
            return Decision(False, "neutral news disabled")
        if bucket == "positive" and not rules["notify_positive"]:
            return Decision(False, "positive news disabled")
        if bucket == "negative" and not rules["notify_negative"]:
            return Decision(False, "negative news disabled")
    why = "watchlist match" if wl_ok else f"importance {importance} >= {rules['min_importance']}"
    if critical:
        why = "CRITICAL event" + (" + watchlist" if wl else "")
    d = Decision(True, why, "watchlist" if wl else "normal", bypass_cooldown=critical)
    if in_quiet_hours(now, rules["quiet_hours"], tz) and not (critical and rules["quiet_hours"].get("critical_bypass", True)):
        d.defer = True
    return d


class NotificationManager:
    def __init__(self, db, redis, http: httpx.AsyncClient):
        self.db, self.redis, self.http = db, redis, http

    # ---- public entry points -------------------------------------------------
    async def process(self, announcement_id) -> list[dict]:
        """Evaluate rules for one analysed announcement and deliver. Returns notification docs created."""
        ann = await self.db["announcements"].find_one({"_id": announcement_id})
        if not ann:
            return []
        analysis = await self.db["analyses"].find_one({"announcement_id": announcement_id})
        rt = await get_runtime(self.db)
        rules, tz = rt["notifications"], rt["timezone"]
        wl_entries = await self.db["watchlist"].find({}).to_list(1000)
        wl = match_watchlist(ann, wl_entries)
        now = utcnow()
        dec = decide(ann, analysis, wl, rules, tz, now)
        created: list[dict] = []
        if not dec.notify:
            log.info("no notification for %s: %s", announcement_id, dec.reason)
            return created
        ev = ann.get("event_id") or announcement_id
        ticker_key = (ann.get("ticker") or ann.get("company") or "x").upper()
        if not dec.bypass_cooldown and await self.redis.exists(f"sp:cool:{ticker_key}"):
            await self._record(ann, ev, "all", "skipped", "cooldown active for this company", dec)
            return created
        for channel, enabled in (("telegram", rules["telegram_enabled"]), ("email", rules["email_enabled"])):
            if not enabled:
                continue
            if not await self.redis.set(f"sp:sent:{ev}:{channel}", "1", nx=True, ex=7 * 86400):
                await self._record(ann, ev, channel, "skipped", "already notified for this event (duplicate source)", dec)
                continue
            doc = await self._record(ann, ev, channel, "deferred" if dec.defer else "pending", dec.reason, dec)
            if not dec.defer:
                await self.deliver(doc["_id"])
            created.append(doc)
        if created and not dec.bypass_cooldown and rules["cooldown_minutes"] > 0:
            await self.redis.set(f"sp:cool:{ticker_key}", "1", ex=int(rules["cooldown_minutes"]) * 60)
        return created

    async def _record(self, ann, ev, channel, status, reason, dec: Decision) -> dict:
        doc = {"announcement_id": ann["_id"], "event_id": ev, "channel": channel, "status": status, "reason": reason,
               "priority": dec.priority, "title": ann["headline"][:200], "ticker": ann.get("ticker"),
               "attempts": 0, "error": None, "created_at": utcnow(), "sent_at": None, "next_attempt_at": None}
        res = await self.db["notifications"].insert_one(doc)
        doc["_id"] = res.inserted_id
        return doc

    async def deliver(self, notification_id) -> str:
        """Send one pending/failed/deferred notification. Updates status + attempts. Returns final status."""
        n = await self.db["notifications"].find_one({"_id": notification_id})
        if not n or n["status"] in ("sent", "skipped", "failed_permanent"):
            return n["status"] if n else "missing"
        ann = await self.db["announcements"].find_one({"_id": n["announcement_id"]})
        analysis = await self.db["analyses"].find_one({"announcement_id": n["announcement_id"]})
        rt = await get_runtime(self.db)
        tz = rt["timezone"]
        wl = match_watchlist(ann, await self.db["watchlist"].find({}).to_list(1000))
        attempts = n["attempts"] + 1
        try:
            if n["channel"] == "telegram":
                token, chat = await get_secret(self.db, "telegram_bot_token"), await get_secret(self.db, "telegram_chat_id")
                await send_telegram(self.http, token, chat, templates.telegram_alert(ann, analysis, tz, bool(wl), n["reason"]), ann.get("url"))
            else:
                r = rt["notifications"]
                user = await get_secret(self.db, "smtp_username")
                subject, plain, html = templates.email_alert(ann, analysis, tz, bool(wl), n["reason"])
                await send_email(host=r["smtp_host"], port=int(r["smtp_port"]), user=user,
                                 password=await get_secret(self.db, "smtp_password"), sender=r["email_from"] or user,
                                 to=r["email_to"], subject=subject, plain=plain, html=html)
        except (TelegramError, EmailError) as exc:
            permanent = getattr(exc, "permanent", False) or attempts >= MAX_ATTEMPTS
            status = "failed_permanent" if permanent else "failed"
            delay = getattr(exc, "retry_after", None) or 60 * (2 ** (attempts - 1))
            await self.db["notifications"].update_one({"_id": n["_id"]}, {"$set": {
                "status": status, "attempts": attempts, "error": str(exc)[:300],
                "next_attempt_at": None if permanent else utcnow() + timedelta(seconds=delay)}})
            if permanent:                                  # let a later duplicate retry? no - release dedupe key only if never sent
                await self.redis.delete(f"sp:sent:{n['event_id']}:{n['channel']}")
            log.warning("notification %s via %s failed (%s): %s", n["_id"], n["channel"], status, exc)
            return status
        now = utcnow()
        await self.db["notifications"].update_one({"_id": n["_id"]}, {"$set": {
            "status": "sent", "attempts": attempts, "error": None, "sent_at": now, "next_attempt_at": None}})
        await self.db["announcements"].update_one({"_id": n["announcement_id"], "notified_at": None}, {"$set": {"notified_at": now}})
        return "sent"

    async def retry_due(self, limit: int = 20) -> int:
        """Retry failed notifications whose backoff elapsed; release deferred ones after quiet hours."""
        rt = await get_runtime(self.db)
        now, n = utcnow(), 0
        cursor = self.db["notifications"].find({"status": "failed", "next_attempt_at": {"$lte": now}}).limit(limit)
        async for d in cursor:
            await self.deliver(d["_id"])
            n += 1
        if not in_quiet_hours(now, rt["notifications"]["quiet_hours"], rt["timezone"]):
            async for d in self.db["notifications"].find({"status": "deferred"}).limit(limit):
                await self.deliver(d["_id"])
                n += 1
        return n

    async def send_test(self, channel: str) -> dict:
        rt = await get_runtime(self.db)
        text = "✅ <b>StockPulse AI</b> test notification. Your channel is configured correctly."
        try:
            if channel == "telegram":
                await send_telegram(self.http, await get_secret(self.db, "telegram_bot_token"),
                                    await get_secret(self.db, "telegram_chat_id"), text)
            else:
                r, user = rt["notifications"], await get_secret(self.db, "smtp_username")
                await send_email(host=r["smtp_host"], port=int(r["smtp_port"]), user=user,
                                 password=await get_secret(self.db, "smtp_password"), sender=r["email_from"] or user, to=r["email_to"],
                                 subject="StockPulse AI test email", plain="StockPulse AI test email. Delivery works.",
                                 html="<p><b>StockPulse AI</b> test email. Delivery works.</p>")
        except (TelegramError, EmailError) as exc:
            return {"ok": False, "error": str(exc)}
        return {"ok": True}

    async def send_daily_summary(self) -> dict:
        rt = await get_runtime(self.db)
        tz = rt["timezone"]
        since = utcnow() - timedelta(hours=24)
        items = []
        async for a in self.db["analyses"].find({"processed_at": {"$gte": since}, "importance": {"$in": ["CRITICAL", "HIGH"]}}).sort("processed_at", -1).limit(25):
            ann = await self.db["announcements"].find_one({"_id": a["announcement_id"]})
            if ann:
                items.append({"ann": ann, "analysis": a})
        label = utcnow().astimezone(ZoneInfo(tz)).strftime("%d %b %Y")
        subject, plain, html, tg = templates.daily_digest(items, tz, label)
        res = {}
        rules = rt["notifications"]
        if rules["telegram_enabled"]:
            try:
                await send_telegram(self.http, await get_secret(self.db, "telegram_bot_token"), await get_secret(self.db, "telegram_chat_id"), tg)
                res["telegram"] = "sent"
            except TelegramError as exc:
                res["telegram"] = f"failed: {exc}"
        if rules["email_enabled"]:
            user = await get_secret(self.db, "smtp_username")
            try:
                await send_email(host=rules["smtp_host"], port=int(rules["smtp_port"]), user=user,
                                 password=await get_secret(self.db, "smtp_password"), sender=rules["email_from"] or user,
                                 to=rules["email_to"], subject=subject, plain=plain, html=html)
                res["email"] = "sent"
            except EmailError as exc:
                res["email"] = f"failed: {exc}"
        await self.db["notifications"].insert_one({"announcement_id": None, "event_id": None, "channel": "digest", "status": "sent" if "sent" in res.values() else "failed",
                                                   "reason": "daily summary", "title": subject, "ticker": None, "priority": "normal", "attempts": 1,
                                                   "error": "; ".join(f"{k}: {v}" for k, v in res.items() if v != "sent") or None,
                                                   "created_at": utcnow(), "sent_at": utcnow(), "next_attempt_at": None})
        return res
