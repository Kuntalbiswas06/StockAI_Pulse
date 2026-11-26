"""Server-Sent Events: pushes new / analysed announcement ids to the dashboard in near real time."""
import asyncio
import json

from fastapi import APIRouter, Depends, Request
from sse_starlette.sse import EventSourceResponse

from api.deps import get_redis_dep, require_api_key
from database.redis_client import PUBSUB_LIVE

router = APIRouter(prefix="/api", tags=["stream"], dependencies=[Depends(require_api_key)])


@router.get("/stream")
async def stream(request: Request, redis=Depends(get_redis_dep)):
    async def gen():
        pubsub = redis.pubsub()
        try:
            await pubsub.subscribe(PUBSUB_LIVE)
            yield {"event": "hello", "data": json.dumps({"ok": True})}
            idle = 0
            while not await request.is_disconnected():
                msg = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
                if msg and msg.get("data"):
                    idle = 0
                    yield {"event": "update", "data": msg["data"]}
                else:
                    idle += 1
                    if idle >= 15:            # keep proxies from closing an idle connection
                        idle = 0
                        yield {"event": "ping", "data": "{}"}
                    await asyncio.sleep(0)
        except Exception:
            yield {"event": "error", "data": json.dumps({"error": "live stream interrupted; the page will reconnect"})}
        finally:
            try:
                await pubsub.unsubscribe(PUBSUB_LIVE)
                await pubsub.aclose()
            except Exception:
                pass

    return EventSourceResponse(gen())
