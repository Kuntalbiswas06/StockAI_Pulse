# API

Interactive docs: `http://localhost:8000/docs`. Every `/api/*` route except `/api/health/live` needs the header
`X-API-Key: <API_KEY from .env>`. The web UI gets it from the nginx proxy. Rate limit: `RATE_LIMIT_PER_MINUTE` per client IP (429 + `Retry-After`).

| Method and path | Purpose |
|---|---|
| `GET /api/health/live` | Liveness (no auth) |
| `GET /api/health/services` | MongoDB, Redis, Ollama (model installed?), AI worker, collectors |
| `GET /api/dashboard` | Today's counts, 12-hour sentiment, latest important items, queue depth, source health |
| `GET /api/announcements` | List/search. Params: `market`, `exchange`, `sentiment` (positive/negative/neutral), `importance` (e.g. `CRITICAL,HIGH`), `watchlist_only`, `q`, `ticker`, `category`, `event_type`, `date_from`, `date_to`, `analysed`, `sort` (detected/published), `page`, `page_size` (max 100) |
| `GET /api/announcements/{id}` | Announcement + AI analysis + event sources + watchlist match |
| `POST /api/announcements/{id}/reanalyze` | Re-queue for analysis |
| `GET/POST /api/watchlist`, `PATCH/DELETE /api/watchlist/{id}`, `GET /api/watchlist/suggest?q=` | Watchlist (`exchange`: NSE, BSE, US; `priority`; per-stock `min_importance`) |
| `GET /api/companies/search?q=`, `GET /api/companies/{ticker}` | Company research |
| `GET /api/notifications`, `POST /api/notifications/test/{telegram\|email}`, `POST /api/notifications/{id}/retry`, `POST /api/notifications/digest` | Notification center |
| `GET/PUT /api/settings`, `PUT /api/settings/secrets`, `GET/PUT /api/settings/rss` | Runtime settings (secrets are write-only) |
| `GET /api/stream` | Server-Sent Events: `update` events with `{type, id}` |

## AI analysis object

`company, ticker, event_type, sentiment (STRONGLY_POSITIVE | POSITIVE | NEUTRAL | NEGATIVE | STRONGLY_NEGATIVE | UNCERTAIN),
importance (CRITICAL | HIGH | MEDIUM | LOW), confidence 0..1, summary, reasoning, key_developments[], financial_figures[{metric,value,period,change}],
potential_opportunities[], potential_risks[], affected_sectors[], time_horizon, source_reliability, market_impact_assessment,
investigate_next[], requires_human_review, five_questions{}, meta{origin, chunks, model, latency_ms, guardrail_notes[], document{}}`
