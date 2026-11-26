"""Minimal async rate limiter (minimum spacing between calls)."""
import asyncio
import time


class RateLimiter:
    def __init__(self, max_per_second: float):
        self._interval = 1.0 / max_per_second if max_per_second > 0 else 0.0
        self._lock = asyncio.Lock()
        self._next = 0.0

    async def wait(self) -> None:
        async with self._lock:
            now = time.monotonic()
            delay = self._next - now
            if delay > 0:
                await asyncio.sleep(delay)
                now = time.monotonic()
            self._next = now + self._interval
