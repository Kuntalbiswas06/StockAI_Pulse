"""MongoDB access (PyMongo async API) and index definitions."""
import logging

from pymongo import ASCENDING, DESCENDING, AsyncMongoClient, IndexModel
from pymongo.asynchronous.database import AsyncDatabase

from config.settings import get_settings

log = logging.getLogger(__name__)

_client: AsyncMongoClient | None = None


def get_client() -> AsyncMongoClient:
    global _client
    if _client is None:
        s = get_settings()
        _client = AsyncMongoClient(
            s.mongo_uri, tz_aware=True, serverSelectionTimeoutMS=5000, appname="stockpulse"
        )
    return _client


def get_db() -> AsyncDatabase:
    return get_client()[get_settings().mongo_db]


async def close_client() -> None:
    global _client
    if _client is not None:
        await _client.close()
        _client = None


INDEXES: dict[str, list[IndexModel]] = {
    "announcements": [
        # Duplicate detection: one document per (source, source_id).
        IndexModel([("dedupe_key", ASCENDING)], unique=True, name="uniq_dedupe_key"),
        IndexModel([("content_hash", ASCENDING)], name="content_hash"),
        IndexModel([("canonical_url", ASCENDING)], name="canonical_url", sparse=True),
        IndexModel([("event_id", ASCENDING)], name="event_id", sparse=True),
        IndexModel([("detected_at", DESCENDING)], name="detected_at"),
        IndexModel([("published_at", DESCENDING)], name="published_at"),
        IndexModel([("ticker", ASCENDING), ("published_at", DESCENDING)], name="ticker_pub"),
        IndexModel([("market", ASCENDING), ("exchange", ASCENDING), ("detected_at", DESCENDING)], name="market_exch"),
        IndexModel([("status", ASCENDING), ("detected_at", ASCENDING)], name="status_detected"),
        IndexModel([("ai_importance", ASCENDING), ("detected_at", DESCENDING)], name="importance_detected"),
        IndexModel([("ai_sentiment", ASCENDING), ("detected_at", DESCENDING)], name="sentiment_detected"),
        IndexModel([("security_code", ASCENDING)], name="security_code", sparse=True),
        IndexModel(
            [("headline", "text"), ("company", "text"), ("ticker", "text"), ("body_text", "text")],
            name="fulltext", weights={"headline": 10, "company": 8, "ticker": 8, "body_text": 1},
            default_language="english",
        ),
    ],
    "events": [
        IndexModel([("fingerprint", ASCENDING)], unique=True, name="uniq_fingerprint"),
        IndexModel([("last_seen_at", DESCENDING)], name="last_seen"),
        IndexModel([("ticker", ASCENDING), ("last_seen_at", DESCENDING)], name="ticker_last"),
    ],
    "analyses": [
        IndexModel([("announcement_id", ASCENDING)], unique=True, name="uniq_announcement"),
        IndexModel([("importance", ASCENDING), ("sentiment", ASCENDING), ("processed_at", DESCENDING)], name="imp_sent"),
        IndexModel([("ticker", ASCENDING), ("processed_at", DESCENDING)], name="ticker_proc"),
        IndexModel([("processed_at", DESCENDING)], name="processed_at"),
    ],
    "watchlist": [
        IndexModel([("exchange", ASCENDING), ("symbol", ASCENDING)], unique=True, name="uniq_symbol"),
    ],
    "notifications": [
        IndexModel([("announcement_id", ASCENDING), ("channel", ASCENDING)], name="ann_channel"),
        IndexModel([("status", ASCENDING), ("created_at", DESCENDING)], name="status_created"),
        IndexModel([("created_at", DESCENDING)], name="created_at"),
    ],
    "source_health": [
        IndexModel([("source", ASCENDING)], unique=True, name="uniq_source"),
    ],
    "collector_state": [
        IndexModel([("source", ASCENDING), ("key", ASCENDING)], unique=True, name="uniq_state"),
    ],
    "settings": [
        IndexModel([("key", ASCENDING)], unique=True, name="uniq_key"),
    ],
    "dead_letters": [
        IndexModel([("created_at", DESCENDING)], name="created_at"),
    ],
}


async def ensure_indexes(db: AsyncDatabase | None = None) -> None:
   if db is None:
    db = get_db()
    for coll, models in INDEXES.items():
        await db[coll].create_indexes(models)
    log.info("MongoDB indexes ensured for %d collections", len(INDEXES))
