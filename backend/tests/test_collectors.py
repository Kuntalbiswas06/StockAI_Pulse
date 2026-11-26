import httpx
import pytest
import respx

from collectors.base_collector import CollectorError
from collectors.bse_collector import BSECollector
from collectors.nse_collector import NSECollector, parse_ist
from collectors.rss_collector import RSSCollector
from collectors.sec_collector import SECCollector

# ---- fixtures: SHAPED like real payloads; they are test data, never shown in the app ----
NSE_PAYLOAD = [
    {"symbol": "KAYNES", "desc": "Bagging/Receipt of Orders/Contracts", "attchmntText": "Order worth Rs 100 crore",
     "attchmntFile": "https://nsearchives.nseindia.com/corporate/x.pdf", "an_dt": "26-Nov-2026 10:32:03", "sm_name": "Kaynes Technology India Limited", "seq_id": "1001"},
    {"symbol": "", "desc": "ignored: no symbol"},
]
BSE_PAYLOAD = {"Table": [{"NEWSID": "abc-1", "SCRIP_CD": 532978, "SLONGNAME": "Bajaj Finserv Ltd", "HEADLINE": "Outcome of Board Meeting",
                          "ATTACHMENTNAME": "abc.pdf", "DissemDT": "2026-11-26T10:32:03.123", "CATEGORYNAME": "Board Meeting"}]}
RSS_XML = """<?xml version="1.0"?><rss version="2.0"><channel><title>t</title>
<item><title>Sensex jumps 500 points</title><link>https://ex.com/a?utm_source=x</link><guid>g1</guid>
<pubDate>Thu, 26 Nov 2026 05:00:00 GMT</pubDate><description>&lt;p&gt;Markets rally&lt;/p&gt;</description></item>
<item><title>No date item</title><link>https://ex.com/b</link></item></channel></rss>"""
SEC_ATOM = """<?xml version="1.0" encoding="ISO-8859-1"?><feed xmlns="http://www.w3.org/2005/Atom"><title>Latest Filings</title>
<entry><title>8-K - NVIDIA CORP (0001045810) (Filer)</title><link href="https://www.sec.gov/Archives/edgar/data/1045810/000104581026000123/0001045810-26-000123-index.htm"/>
<summary type="html">&lt;b&gt;Filed:&lt;/b&gt; 2026-11-26 &lt;b&gt;AccNo:&lt;/b&gt; 0001045810-26-000123 &lt;b&gt;Size:&lt;/b&gt; 1 MB</summary>
<updated>2026-11-26T09:15:23-05:00</updated><id>urn:tag:sec.gov,2008:accession-number=0001045810-26-000123</id></entry>
<entry><title>8-K - SOME PRIVATE LLC (0009999999) (Filer)</title><link href="https://x"/><summary>AccNo: 0009999999-26-000001</summary>
<updated>2026-11-26T09:15:23-05:00</updated><id>urn:tag:sec.gov,2008:accession-number=0009999999-26-000001</id></entry></feed>"""


def test_nse_parse_and_ist_timestamp(db, redis):
    items = NSECollector(db, redis).parse(NSE_PAYLOAD)
    assert len(items) == 1
    a = items[0]
    assert (a.ticker, a.exchange, a.market, a.source_id) == ("KAYNES", "NSE", "IN", "1001")
    assert a.published_at.isoformat() == "2026-11-26T05:02:03+00:00"      # 10:32:03 IST == 05:02:03 UTC
    assert a.document_urls == ["https://nsearchives.nseindia.com/corporate/x.pdf"]


def test_nse_bad_timestamp_is_none_not_fabricated():
    assert parse_ist("garbage") is None and parse_ist(None) is None


def test_bse_parse(db, redis):
    a = BSECollector(db, redis).parse(BSE_PAYLOAD)[0]
    assert (a.ticker, a.exchange, a.security_code) == ("532978", "BSE", "532978")
    assert a.published_at.hour == 5 and a.document_urls[0].endswith("/abc.pdf")


def test_rss_parse_keeps_missing_pubdate_none(db, redis):
    items = RSSCollector(db, redis).parse(RSS_XML, {"id": "t", "market": "IN"})
    assert items[0].published_at is not None and items[0].body_text == "Markets rally"
    assert items[1].published_at is None


def test_sec_parse_filters_unlisted_and_converts_timezone(db, redis):
    c = SECCollector(db, redis)
    c._tickers = {"0001045810": ("NVDA", "NVIDIA CORP", "NASDAQ")}
    items = c.parse_feed(SEC_ATOM, "8-K")
    assert len(items) == 1
    a = items[0]
    assert (a.ticker, a.exchange, a.source_id) == ("NVDA", "NASDAQ", "0001045810-26-000123")
    assert a.published_at.isoformat() == "2026-11-26T14:15:23+00:00"


@respx.mock
async def test_base_get_raises_collector_error_on_429_and_blocks_trigger_backoff(db, redis):
    respx.get("https://www.nseindia.com/").respond(200)
    respx.get("https://www.nseindia.com/api/corporate-announcements").respond(429, headers={"Retry-After": "30"})
    c = NSECollector(db, redis)
    with pytest.raises(CollectorError, match="429"):
        await c.fetch()
    await c._record_failure(CollectorError("x"))
    h = await db["source_health"].find_one({"source": "nse"})
    assert h["status"] == "degraded" and h["consecutive_failures"] == 1
    assert c.backoff_seconds() >= c.poll_seconds * 0.8


@respx.mock
async def test_full_cycle_nse_stores_and_health_ok(db, redis):
    respx.get("https://www.nseindia.com/").respond(200)
    respx.get("https://www.nseindia.com/api/corporate-announcements").respond(200, json=NSE_PAYLOAD)
    c = NSECollector(db, redis)
    stats = await c.run_once()
    await c._record_success(stats)
    assert stats["new"] == 1 and (await c.run_once())["duplicate"] == 1
    assert (await db["source_health"].find_one({"source": "nse"}))["status"] == "healthy"
