import os

os.environ.setdefault("API_KEY", "test-key")
os.environ.setdefault("TEXT_SEARCH", "false")
os.environ.setdefault("DOCUMENTS_DIR", "/tmp/sp-docs")

import fakeredis.aioredis
import pytest
from mongomock_motor import AsyncMongoMockClient
from pymongo import ASCENDING, IndexModel


@pytest.fixture
async def db():
    d = AsyncMongoMockClient()["test"]
    # mongomock has no text-index support; create the uniqueness indexes that matter for dedup logic
    await d["announcements"].create_indexes([IndexModel([("dedupe_key", ASCENDING)], unique=True)])
    await d["events"].create_indexes([IndexModel([("fingerprint", ASCENDING)], unique=True)])
    await d["watchlist"].create_indexes([IndexModel([("exchange", ASCENDING), ("symbol", ASCENDING)], unique=True)])
    return d


@pytest.fixture
async def redis():
    r = fakeredis.aioredis.FakeRedis(decode_responses=True)
    yield r
    await r.aclose()


from datetime import datetime, timezone  # noqa: E402

from models.announcement import RawAnnouncement  # noqa: E402


def make_raw(**kw) -> RawAnnouncement:
    base = dict(source="nse", source_id="1", market="IN", exchange="NSE", company="Kaynes Technology India Ltd", ticker="KAYNES",
                category="Updates", headline="KAYNES: Receipt of order worth Rs 450 crore",
                body_text="Kaynes Technology has received a purchase order worth Rs 450 crore from a defence customer. Delivery over 24 months.",
                url="https://example.com/a.pdf", published_at=datetime(2026, 11, 26, 5, 0, tzinfo=timezone.utc))
    base.update(kw)
    return RawAnnouncement(**base)


GOOD_AI = {
    "company": "Kaynes Technology", "ticker": "KAYNES", "event_type": "Order Win", "sentiment": "POSITIVE", "importance": "HIGH",
    "confidence": 0.82, "summary": "Kaynes received a Rs 450 crore order.", "reasoning": "Large order improves visibility.",
    "key_developments": ["Purchase order from defence customer"],
    "financial_figures": [{"metric": "Order value", "value": "Rs 450 crore", "period": None, "change": None}],
    "potential_opportunities": ["Revenue visibility"], "potential_risks": ["Execution risk"], "affected_sectors": ["Defence electronics"],
    "time_horizon": "MEDIUM_TERM", "market_impact_assessment": "MODERATE", "investigate_next": ["Payment terms"], "requires_human_review": False,
}


class FakeOllama:
    """Stands in for OllamaClient. `responses` is consumed in order; exceptions are raised."""
    def __init__(self, responses):
        from ai.ollama_client import OllamaConfig
        self.cfg = OllamaConfig(base_url="http://x", model="fake:1b")
        self.responses, self.calls = list(responses), []

    async def generate_json(self, system, user):
        self.calls.append(user)
        r = self.responses.pop(0) if self.responses else self.responses_default
        if isinstance(r, Exception):
            raise r
        return r

    responses_default = GOOD_AI

    async def aclose(self):
        pass
