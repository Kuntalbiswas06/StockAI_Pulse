"""Live source check: fetches once from each collector WITHOUT touching MongoDB/Redis.

Run inside the stack:   docker compose run --rm backend python /app/scripts/verify_sources.py
Or locally:             cd backend && SEC_USER_AGENT="YourApp you@example.com" python ../scripts/verify_sources.py
Prints an honest pass/fail per source. A failure is information about the source, not a bug to hide.
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "backend"))

from collectors.bse_collector import BSECollector
from collectors.nse_collector import NSECollector
from collectors.rss_collector import DEFAULT_FEEDS, RSSCollector
from collectors.sec_collector import SECCollector


class _Coll:
    async def find_one(self, *a, **k): return None
    async def update_one(self, *a, **k): return None


class _Db(dict):
    def __missing__(self, k): return _Coll()


async def check(c):
    try:
        items = await c.fetch()
    except Exception as exc:
        print(f"[FAIL] {c.name:6} {type(exc).__name__}: {exc}")
        return False
    newest = max((i.published_at for i in items if i.published_at), default=None)
    print(f"[ OK ] {c.name:6} {len(items)} items; newest published_at={newest}")
    for i in items[:3]:
        print(f"         - {i.exchange} {i.ticker or '-'} | {i.headline[:90]}")
    return bool(items)


async def main():
    db = _Db()
    results = [await check(c) for c in (SECCollector(db, None), NSECollector(db, None), BSECollector(db, None), RSSCollector(db, None))]
    print(f"\n{sum(results)}/{len(results)} sources returned data")
    sys.exit(0 if all(results) else 1)

asyncio.run(main())
