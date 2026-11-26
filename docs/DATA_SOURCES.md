# Data Sources: Access Reality Check

Verified/researched 2026-11-26. Re-check before relying on any of these; exchange websites change without notice.

| Source | Official? | Free? | Mechanism | Limits / Caveats |
|---|---|---|---|---|
| SEC EDGAR | Yes | Yes | `https://data.sec.gov/submissions/CIK##########.json`, `https://www.sec.gov/files/company_tickers.json`, Atom "current filings" feed | Must send a declared `User-Agent` (name + email). Max 10 req/s per user across all machines. Undeclared bots get 403/429 and may be IP-blocked. Submissions API is near real-time (typically < 1 s delay). |
| NSE India | No public official API | Yes (site endpoints) | JSON endpoints used by nseindia website (e.g. `/api/corporate-announcements?index=equities`). Requires cookie priming (visit home page first) and browser-like headers. | Anti-bot protections; endpoints undocumented and may change or block. Third-party reports say NSE moved its domain to `nseindia.in`, so the base URL is configurable (`NSE_BASE_URL`). Keep to ~1 request / 30-60 s. Not an official feed: **best-effort adapter**. The official real-time feed is a paid data product. |
| BSE India | No public free official API | Yes (site endpoints) | JSON endpoints behind bseindia.com (`api.bseindia.com/BseIndiaAPI/api/AnnSubCategoryGetData/w`), needs `Referer`/`Origin` headers. | Undocumented; BSE sells its corporate data feed commercially. Best-effort adapter with conservative polling. |
| Financial RSS | Publisher-provided | Yes | Standard RSS/Atom | Each publisher has own terms; we store headline, link, summary only (no full article scraping). |

## Design consequences

* Every collector reports **source health** (last success, last error, consecutive failures) to MongoDB and the dashboard. A blocked NSE/BSE endpoint is shown honestly as degraded, never silently faked.
* NSE/BSE adapters sit behind the `BaseCollector` interface, so a licensed vendor feed can be swapped in without touching the rest of the pipeline.
* We do not bypass authentication, CAPTCHAs, or rate limits. If an endpoint answers 403/429 we back off exponentially and surface the error.
* The sandbox where this code was written cannot guarantee live access to NSE/BSE, so exchange collectors are tested against recorded fixtures; **live behaviour must be verified on your machine** (see `scripts/verify_sources.py`, added in Phase 2).

## Sources
* SEC fair access: https://www.sec.gov/search-filings/edgar-application-programming-interfaces and https://www.sec.gov/developer
* BSE data products: https://www.bseindia.com/market_data_products.html
