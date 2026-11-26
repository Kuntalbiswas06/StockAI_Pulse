from datetime import datetime, timezone

import httpx
import pytest
import respx

from notifications import templates
from notifications.email import EmailError
from notifications.notification_manager import NotificationManager, decide, in_quiet_hours
from notifications.telegram import TelegramError, send_telegram
from services.runtime_config import defaults, save_runtime, save_secrets
from services.watchlist import match_watchlist
from tests.conftest import GOOD_AI, make_raw
from services.ingest import ingest
from utils.timeutil import utcnow

RULES = defaults()["notifications"]
NOW = datetime(2026, 11, 26, 12, 0, tzinfo=timezone.utc)
ANN = {"_id": 1, "headline": "X: order", "exchange": "NSE", "ticker": "KAYNES", "source": "nse", "company": "Kaynes Technology India Ltd"}


def an(**kw):
    return {**GOOD_AI, **kw}


def test_decide_threshold_and_sentiment_filters():
    assert decide(ANN, an(importance="LOW"), None, RULES, "UTC", NOW).notify is False
    assert decide(ANN, an(importance="HIGH"), None, RULES, "UTC", NOW).notify is True
    assert decide(ANN, an(importance="HIGH", sentiment="NEUTRAL"), None, RULES, "UTC", NOW).notify is False   # neutral disabled
    r = {**RULES, "notify_positive": False}
    assert decide(ANN, an(importance="HIGH"), None, r, "UTC", NOW).notify is False
    assert decide(ANN, an(importance="CRITICAL"), None, r, "UTC", NOW).notify is True                        # critical ignores sentiment filters


def test_decide_watchlist_overrides_threshold():
    wl = {"symbol": "KAYNES", "exchange": "NSE"}
    d = decide(ANN, an(importance="LOW", sentiment="NEUTRAL"), wl, RULES, "UTC", NOW)
    assert d.notify and d.priority == "watchlist"
    wl2 = {**wl, "min_importance": "HIGH"}
    assert decide(ANN, an(importance="MEDIUM"), wl2, RULES, "UTC", NOW).notify is False


def test_quiet_hours_cross_midnight_and_critical_bypass():
    qh = {"enabled": True, "start": "23:00", "end": "07:00", "critical_bypass": True}
    night = datetime(2026, 11, 26, 2, 0, tzinfo=timezone.utc)
    assert in_quiet_hours(night, qh, "UTC") and not in_quiet_hours(NOW, qh, "UTC")
    r = {**RULES, "quiet_hours": qh}
    assert decide(ANN, an(importance="HIGH"), None, r, "UTC", night).defer is True
    assert decide(ANN, an(importance="CRITICAL"), None, r, "UTC", night).defer is False


def test_unanalysed_only_alerts_for_critical_keywords():
    assert decide({**ANN, "headline": "Company files for bankruptcy"}, None, None, RULES, "UTC", NOW).notify
    assert not decide(ANN, None, None, RULES, "UTC", NOW).notify


def test_watchlist_matching():
    entries = [{"exchange": "NSE", "symbol": "RELIANCE", "name": "Reliance Industries"}, {"exchange": "US", "symbol": "NVDA"}]
    assert match_watchlist({"exchange": "NSE", "ticker": "RELIANCE"}, entries)
    assert match_watchlist({"exchange": "BSE", "ticker": "500325", "company": "Reliance Industries Ltd"}, entries)   # name alias catches BSE
    assert match_watchlist({"exchange": "NASDAQ", "ticker": "NVDA", "market": "US"}, entries)
    assert not match_watchlist({"exchange": "NSE", "ticker": "BEL", "company": "Bharat Electronics"}, entries)


def test_templates_show_both_timestamps_and_never_fake_missing_publish_time():
    ann = {**ANN, "published_at": None, "detected_at": NOW, "url": "https://e.com/a"}
    msg = templates.telegram_alert(ann, an(), "Asia/Kolkata", True, "watchlist match")
    assert "not provided by source" in msg and "Detected:" in msg and "WATCHLIST" in msg and "not investment advice" in msg
    subject, plain, html = templates.email_alert(ann, an(), "UTC", False, "r")
    assert "HIGH" in subject and "View original" in html and "Original: https://e.com/a" in plain


def test_telegram_html_is_escaped():
    msg = templates.telegram_alert({**ANN, "headline": "<b>x</b> & y", "detected_at": NOW}, an(summary="a <script> b"), "UTC", False, "r")
    assert "<script>" not in msg and "&lt;script&gt;" in msg


@respx.mock
async def test_telegram_success_and_errors():
    async with httpx.AsyncClient() as http:
        respx.post("https://api.telegram.org/botTOKEN/sendMessage").mock(return_value=httpx.Response(200, json={"ok": True, "result": {"message_id": 7}}))
        assert (await send_telegram(http, "TOKEN", "1", "hi"))["message_id"] == 7
        respx.post("https://api.telegram.org/botBAD/sendMessage").mock(return_value=httpx.Response(401, json={"ok": False, "description": "Unauthorized"}))
        with pytest.raises(TelegramError) as e:
            await send_telegram(http, "BAD", "1", "hi")
        assert e.value.permanent and "BAD" not in str(e.value)       # token never leaks into errors
        respx.post("https://api.telegram.org/botRL/sendMessage").mock(return_value=httpx.Response(429, json={"ok": False, "parameters": {"retry_after": 9}}))
        with pytest.raises(TelegramError) as e:
            await send_telegram(http, "RL", "1", "hi")
        assert e.value.retry_after == 9 and not e.value.permanent
        with pytest.raises(TelegramError):
            await send_telegram(http, "", "", "hi")


# ---- manager end-to-end (mongomock + fakeredis) ------------------------------------------------
async def _setup(db, redis, **ann_kw):
    _, ann_id = await ingest(db, redis, make_raw(**ann_kw))
    await db["analyses"].insert_one({"announcement_id": ann_id, **GOOD_AI, "processed_at": utcnow()})
    ann = await db["announcements"].find_one({"_id": ann_id})
    return ann_id, ann


@respx.mock
async def test_manager_sends_once_per_event_and_records_history(db, redis, monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "T"); monkeypatch.setenv("TELEGRAM_CHAT_ID", "9")
    from config.settings import get_settings; get_settings.cache_clear()
    await save_runtime(db, {"notifications": {"email_enabled": False}})
    route = respx.post("https://api.telegram.org/botT/sendMessage").mock(return_value=httpx.Response(200, json={"ok": True, "result": {"message_id": 1}}))
    ann_id, ann = await _setup(db, redis)
    async with httpx.AsyncClient() as http:
        mgr = NotificationManager(db, redis, http)
        docs = await mgr.process(ann_id)
        assert len(docs) == 1 and route.call_count == 1
        n = await db["notifications"].find_one({"channel": "telegram"})
        assert n["status"] == "sent" and n["sent_at"]
        assert (await db["announcements"].find_one({"_id": ann_id}))["notified_at"] is not None
        await redis.delete(f"sp:cool:{ann['ticker']}")                       # cooldown off, dedupe must still hold
        await mgr.process(ann_id)
        assert route.call_count == 1
        skipped = await db["notifications"].find_one({"status": "skipped"})
        assert "already notified" in skipped["reason"]
    get_settings.cache_clear()


@respx.mock
async def test_cross_source_duplicate_never_notifies_twice(db, redis, monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "T"); monkeypatch.setenv("TELEGRAM_CHAT_ID", "9")
    from config.settings import get_settings; get_settings.cache_clear()
    await save_runtime(db, {"notifications": {"email_enabled": False, "cooldown_minutes": 0}})
    route = respx.post("https://api.telegram.org/botT/sendMessage").mock(return_value=httpx.Response(200, json={"ok": True, "result": {"message_id": 1}}))
    a1, _ = await _setup(db, redis)
    res, a2 = await ingest(db, redis, make_raw(source="bse", source_id="b1", exchange="BSE", url="https://bse.example/x"))
    assert res.value == "linked"
    async with httpx.AsyncClient() as http:
        mgr = NotificationManager(db, redis, http)
        await mgr.process(a1)
        await mgr.process(a2)           # linked announcement: same event id -> blocked by dedupe key
    assert route.call_count == 1
    get_settings.cache_clear()


@respx.mock
async def test_failure_is_recorded_retried_and_eventually_permanent(db, redis, monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "T"); monkeypatch.setenv("TELEGRAM_CHAT_ID", "9")
    from config.settings import get_settings; get_settings.cache_clear()
    await save_runtime(db, {"notifications": {"email_enabled": False}})
    respx.post("https://api.telegram.org/botT/sendMessage").mock(return_value=httpx.Response(500, json={"ok": False, "description": "oops"}))
    ann_id, _ = await _setup(db, redis)
    async with httpx.AsyncClient() as http:
        mgr = NotificationManager(db, redis, http)
        await mgr.process(ann_id)
        n = await db["notifications"].find_one({"channel": "telegram"})
        assert n["status"] == "failed" and n["attempts"] == 1 and n["error"]
        for _ in range(2):
            await db["notifications"].update_one({"_id": n["_id"]}, {"$set": {"next_attempt_at": utcnow().replace(year=2020)}})
            await mgr.retry_due()
        assert (await db["notifications"].find_one({"_id": n["_id"]}))["status"] == "failed_permanent"
    get_settings.cache_clear()


async def test_email_auth_failure_reports_clearly(db, redis, monkeypatch):
    import notifications.notification_manager as nm
    async def boom(**kw):
        raise EmailError("SMTP authentication failed - Gmail needs an App Password", permanent=True)
    monkeypatch.setattr(nm, "send_email", boom)
    async with httpx.AsyncClient() as http:
        res = await NotificationManager(db, redis, http).send_test("email")
    assert res["ok"] is False and "App Password" in res["error"]


async def test_secrets_are_encrypted_at_rest(db, monkeypatch):
    from cryptography.fernet import Fernet
    from config.settings import get_settings
    monkeypatch.setenv("SECRETS_ENCRYPTION_KEY", Fernet.generate_key().decode()); get_settings.cache_clear()
    from services.runtime_config import get_secret
    await save_secrets(db, {"telegram_bot_token": "123456:SECRETVALUE"})
    raw = (await db["settings"].find_one({"key": "secrets"}))["value"]["telegram_bot_token"]
    assert "SECRETVALUE" not in raw and await get_secret(db, "telegram_bot_token") == "123456:SECRETVALUE"
    monkeypatch.setenv("SECRETS_ENCRYPTION_KEY", ""); get_settings.cache_clear()
    with pytest.raises(RuntimeError):
        await save_secrets(db, {"telegram_bot_token": "x"})
    get_settings.cache_clear()
