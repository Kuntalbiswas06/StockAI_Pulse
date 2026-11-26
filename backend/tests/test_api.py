from datetime import timedelta

import httpx
import pytest

from api.deps import get_database, get_redis_dep
from main import app
from services.ingest import ingest
from tests.conftest import GOOD_AI, make_raw
from utils.timeutil import utcnow

H = {"X-API-Key": "test-key"}


@pytest.fixture
async def client(db, redis):
    app.dependency_overrides[get_database] = lambda: db
    app.dependency_overrides[get_redis_dep] = lambda: redis
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t", headers=H) as c:
        yield c
    app.dependency_overrides.clear()


async def seed(db, redis, ticker="KAYNES", importance="HIGH", sentiment="POSITIVE", n="1", **kw):
    _, aid = await ingest(db, redis, make_raw(ticker=ticker, source_id=n, headline=f"{ticker}: order {n}", **kw))
    await db["analyses"].insert_one({"announcement_id": aid, **GOOD_AI, "importance": importance, "sentiment": sentiment, "processed_at": utcnow()})
    await db["announcements"].update_one({"_id": aid}, {"$set": {"status": "analysed", "ai_importance": importance, "ai_sentiment": sentiment,
                                                                    "ai_event_type": "Order Win", "ai_summary": "s", "ai_confidence": .8}})
    return aid


async def test_auth_required_and_live_is_open(client):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as anon:
        assert (await anon.get("/api/announcements")).status_code == 401
        assert (await anon.get("/api/announcements", headers={"X-API-Key": "wrong"})).status_code == 401
        assert (await anon.get("/api/health/live")).status_code == 200


async def test_list_filters_search_pagination(client, db, redis):
    await seed(db, redis, "KAYNES", "HIGH", "POSITIVE", "1")
    await seed(db, redis, "BEL", "CRITICAL", "NEGATIVE", "2", company="Bharat Electronics")
    await seed(db, redis, "TCS", "LOW", "NEUTRAL", "3", company="Tata Consultancy")
    r = (await client.get("/api/announcements")).json()
    assert r["total"] == 3 and r["pages"] == 1
    assert [i["ticker"] for i in (await client.get("/api/announcements", params={"importance": "CRITICAL,HIGH"})).json()["items"]].count("TCS") == 0
    assert (await client.get("/api/announcements", params={"sentiment": "negative"})).json()["total"] == 1
    assert (await client.get("/api/announcements", params={"q": "bharat"})).json()["total"] == 1
    assert (await client.get("/api/announcements", params={"ticker": "tcs"})).json()["total"] == 1
    assert (await client.get("/api/announcements", params={"page_size": 2})).json()["pages"] == 2
    assert (await client.get("/api/announcements", params={"date_from": "2999-01-01"})).json()["total"] == 0
    assert (await client.get("/api/announcements", params={"date_from": "garbage"})).status_code == 422
    assert (await client.get("/api/announcements", params={"page_size": 5000})).status_code == 422


async def test_list_hides_linked_duplicates_but_detail_shows_all_sources(client, db, redis):
    aid = await seed(db, redis)
    await ingest(db, redis, make_raw(source="bse", source_id="b", exchange="BSE", headline="KAYNES: order 1", url="https://bse.example/y"))
    items = (await client.get("/api/announcements")).json()["items"]
    assert len(items) == 1 and items[0]["source_count"] == 2
    d = (await client.get(f"/api/announcements/{aid}")).json()
    assert len(d["event"]["sources"]) == 2 and d["analysis"]["importance"] == "HIGH"
    assert "raw" in d["announcement"]
    assert (await client.get("/api/announcements/not-an-id")).status_code == 404


async def test_watchlist_crud_filter_and_validation(client, db, redis):
    await seed(db, redis, "KAYNES", n="1")
    await seed(db, redis, "BEL", n="2", company="Bharat Electronics")
    r = await client.post("/api/watchlist", json={"exchange": "NSE", "symbol": "kaynes", "priority": "high"})
    assert r.status_code == 201 and r.json()["symbol"] == "KAYNES"
    assert (await client.post("/api/watchlist", json={"exchange": "NSE", "symbol": "KAYNES"})).status_code == 409
    assert (await client.post("/api/watchlist", json={"exchange": "NSE", "symbol": "bad symbol!"})).status_code == 422
    items = (await client.get("/api/announcements", params={"watchlist_only": True})).json()["items"]
    assert [i["ticker"] for i in items] == ["KAYNES"] and items[0]["watchlist"] is True
    w = (await client.get("/api/watchlist")).json()["items"][0]
    assert w["announcement_count"] == 1 and w["latest"]["ai_sentiment"] == "POSITIVE"
    wid = r.json()["id"]
    assert (await client.patch(f"/api/watchlist/{wid}", json={"min_importance": "CRITICAL"})).json()["min_importance"] == "CRITICAL"
    assert (await client.delete(f"/api/watchlist/{wid}")).status_code == 204
    assert (await client.delete(f"/api/watchlist/{wid}")).status_code == 404


async def test_settings_never_return_secrets_and_validate(client, db, monkeypatch):
    from cryptography.fernet import Fernet
    from config.settings import get_settings
    monkeypatch.setenv("SECRETS_ENCRYPTION_KEY", Fernet.generate_key().decode()); get_settings.cache_clear()
    r = await client.put("/api/settings/secrets", json={"telegram_bot_token": "999:ABCSECRET", "smtp_password": "pw-secret"})
    assert r.status_code == 200 and r.json()["secrets_configured"]["telegram_bot_token"] is True
    body = (await client.get("/api/settings")).text
    assert "ABCSECRET" not in body and "pw-secret" not in body
    assert (await client.put("/api/settings", json={"ai": {"model": "llama3.2:3b", "temperature": 0.2}})).json()["ai"]["model"] == "llama3.2:3b"
    assert (await client.put("/api/settings", json={"ai": {"temperature": 9}})).status_code == 422
    assert (await client.put("/api/settings", json={"timezone": "Mars/Base"})).status_code == 422
    assert (await client.put("/api/settings", json={"notifications": {"quiet_hours": {"start": "25:99"}}})).status_code == 422
    get_settings.cache_clear()


async def test_secrets_refused_without_encryption_key(client, monkeypatch):
    from config.settings import get_settings
    monkeypatch.setenv("SECRETS_ENCRYPTION_KEY", ""); get_settings.cache_clear()
    r = await client.put("/api/settings/secrets", json={"smtp_password": "x"})
    assert r.status_code == 400 and ".env" in r.json()["detail"]
    get_settings.cache_clear()


async def test_dashboard_company_notifications_reanalyze(client, db, redis):
    aid = await seed(db, redis, "KAYNES", "CRITICAL", "NEGATIVE", "1")
    await seed(db, redis, "NVDA", "HIGH", "POSITIVE", "2", market="US", exchange="NASDAQ", company="NVIDIA")
    d = (await client.get("/api/dashboard")).json()
    assert d["today"]["total"] == 2 and d["today"]["critical"] == 1 and d["today"]["positive"] == 1 and d["monitored_companies"] == 2
    assert len(d["sentiment_by_hour"]) == 12 and d["latest_important"]
    c = (await client.get("/api/companies/KAYNES")).json()
    assert c["profile"]["announcement_count"] == 1 and c["timeline"]
    assert (await client.get("/api/companies/ZZZZ")).status_code == 404
    assert (await client.get("/api/companies/search", params={"q": "nvid"})).json()["items"][0]["ticker"] == "NVDA"
    await db["notifications"].insert_one({"announcement_id": aid, "event_id": aid, "channel": "telegram", "status": "failed", "created_at": utcnow(), "attempts": 1})
    n = (await client.get("/api/notifications", params={"status": "failed"})).json()
    assert n["total"] == 1 and n["counts"]["failed"] == 1
    assert (await client.post(f"/api/announcements/{aid}/reanalyze")).json() == {"queued": True}
    assert (await db["announcements"].find_one({"_id": aid}))["status"] == "pending"
    assert await db["analyses"].count_documents({"announcement_id": aid}) == 0
