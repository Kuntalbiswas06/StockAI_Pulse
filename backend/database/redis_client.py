"""Redis client + stream names shared by all services."""
import redis.asyncio as aioredis

from config.settings import get_settings

# Redis Streams with consumer groups give us: durable queues (AOF), at-least-once
# delivery, pending-entry recovery after crashes, and per-message retry counts.
STREAM_ANALYSIS = "sp:stream:analysis"
STREAM_NOTIFY = "sp:stream:notify"
STREAM_DEAD = "sp:stream:dead"
GROUP_ANALYSIS = "ai-workers"
GROUP_NOTIFY = "notifiers"
PUBSUB_LIVE = "sp:live"          # dashboard live-update channel (SSE fan-out)

_redis: aioredis.Redis | None = None


def get_redis() -> aioredis.Redis:
    global _redis
    if _redis is None:
        _redis = aioredis.from_url(get_settings().redis_url, decode_responses=True)
    return _redis


async def close_redis() -> None:
    global _redis
    if _redis is not None:
        await _redis.aclose()
        _redis = None
