"""Integration: NSE collector -> dedup -> Redis -> AI worker -> MongoDB -> notification -> history (all mocked I/O)."""
import httpx
import respx

from collectors.nse_collector import NSECollector
from config.settings import get_settings
from database.redis_client import GROUP_ANALYSIS, STREAM_ANALYSIS, STREAM_NOTIFY, GROUP_NOTIFY
from notifications.notification_manager import NotificationManager
from services.runtime_config import save_runtime
from tests.conftest import GOOD_AI
from tests.test_workers import drain, worker
from workers.ai_worker import ensure_group

NSE_ROWS = [{"symbol": "KAYNES", "sm_name": "Kaynes Technology India Limited", "desc": "Receipt of Order",
             "attchmntText": "Kaynes Technology has received a purchase order worth Rs 450 crore from a defence customer.",
             "attchmntFile": "https://nsearchives.example/kaynes.pdf", "an_dt": "26-Nov-2026 10:32:03", "seq_id": "S-1"}]


@respx.mock
async def test_full_pipeline(db, redis, monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "T"); monkeypatch.setenv("TELEGRAM_CHAT_ID", "9")
    get_settings.cache_clear()
    await save_runtime(db, {"notifications": {"email_enabled": False}})
    await db["watchlist"].insert_one({"exchange": "NSE", "symbol": "KAYNES", "priority": "high"})
    respx.get("https://www.nseindia.com/").mock(return_value=httpx.Response(200, text="ok"))
    respx.get("https://www.nseindia.com/api/corporate-announcements").mock(return_value=httpx.Response(200, json=NSE_ROWS))
    tg = respx.post("https://api.telegram.org/botT/sendMessage").mock(return_value=httpx.Response(200, json={"ok": True, "result": {"message_id": 5}}))

    # 1. collect (twice: the second poll must not duplicate anything)
    async with httpx.AsyncClient(follow_redirects=True) as http:
        c = NSECollector(db, redis, http)
        assert (await c.run_once())["new"] == 1
        assert (await c.run_once())["duplicate"] == 1
    ann = await db["announcements"].find_one({})
    assert ann["published_at"].hour == 5 and ann["detected_at"] > ann["published_at"] and ann["status"] == "pending"
    assert await redis.xlen(STREAM_ANALYSIS) == 1

    # 2. AI worker (PDF download fails in the mock -> falls back to feed text, honestly noted)
    respx.get("https://nsearchives.example/kaynes.pdf").mock(return_value=httpx.Response(404))
    w, _ = worker(db, redis, [GOOD_AI])
    await ensure_group(redis, STREAM_ANALYSIS, GROUP_ANALYSIS)
    assert await drain(w, redis) == ["done"]
    a = await db["analyses"].find_one({})
    assert a["meta"]["origin"] == "feed summary text" and any("PDF unusable" in n for n in a["meta"]["guardrail_notes"])
    assert a["importance"] == "HIGH" and a["five_questions"]["what_happened"]

    # 3. notification (watchlist + HIGH)
    await ensure_group(redis, STREAM_NOTIFY, GROUP_NOTIFY)
    msgs = await redis.xrange(STREAM_NOTIFY)
    assert len(msgs) == 1
    async with httpx.AsyncClient() as http:
        from bson import ObjectId
        await NotificationManager(db, redis, http).process(ObjectId(msgs[0][1]["announcement_id"]))
    assert tg.call_count == 1
    text = tg.calls[0].request.content.decode()
    assert "WATCHLIST" in text and "Kaynes" in text
    n = await db["notifications"].find_one({})
    assert n["status"] == "sent" and n["priority"] == "watchlist"
    done = await db["announcements"].find_one({})
    assert done["notified_at"] and done["processed_at"] and done["published_at"] and done["detected_at"]
    get_settings.cache_clear()
