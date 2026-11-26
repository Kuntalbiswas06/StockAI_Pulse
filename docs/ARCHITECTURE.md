# Architecture

## Services (docker-compose.yml)

| Service | Role | Notes |
|---|---|---|
| frontend | nginx serving the React build; proxies `/api` to the backend and injects `X-API-Key` | `127.0.0.1:3000` |
| backend | FastAPI REST + SSE | `127.0.0.1:8000`, `/docs` |
| news-collector | SEC, NSE, BSE, RSS collectors in one asyncio process | `python -m workers.collector_main` |
| ai-worker | Redis Streams consumer → Ollama → MongoDB | `python -m workers.ai_worker` |
| notification-worker | rules, cooldown, quiet hours, Telegram, Gmail, daily digest, retention | `python -m workers.notification_worker` |
| mongodb | persistent store (volume `mongo_data`) | WiredTiger cache 0.5 GB |
| redis | queues, dedupe keys, cooldown, rate limit (AOF on, volume `redis_data`) | 256 MB, `noeviction` |
| ollama | local model server (volume `ollama_data`) | GPU via `docker-compose.gpu.yml` |
| ollama-init | one-shot `ollama pull $OLLAMA_MODEL` | run manually |

Readiness: every service has a healthcheck and `depends_on: condition: service_healthy`. Workers additionally wait for
MongoDB and Redis themselves on start (up to 60 s), because compose ordering alone is not a guarantee.

## Data flow

1. **Collector** polls a source (rate limited, exponential backoff with jitter, health recorded in `source_health`).
2. **Ingest** (`services/ingest.py`): normalise → `dedupe_key` (source+id) → cross-source match (content hash, canonical URL,
   fuzzy headline within 48 h for the same ticker) → insert into `announcements` (status `pending`), create or extend an `events` record.
3. The announcement id is added to Redis Stream `sp:stream:analysis`. If Redis fails the document stays `pending` and `requeue_pending()` picks it up on the next start.
4. **ai-worker** reads via a consumer group. Stale pending entries are reclaimed (crash recovery). Per message:
   fetch PDF (size-capped, `%PDF` checked, cached by URL hash) → PyMuPDF text → OCR fallback → chunk → Ollama (JSON mode)
   → schema validation (retry with the error) → guardrails → store in `analyses`, denormalise `ai_*` fields onto the announcement.
5. Outcomes: `done`; `ollama_down` (message stays queued, exponential backoff up to 5 min, never counted as a failure);
   invalid output (retried until 4 deliveries, then dead-letter: stream + `dead_letters` collection + status `analysis_failed`).
6. The id goes to `sp:stream:notify`. **notification-worker** evaluates rules (`notification_manager.decide`), applies quiet hours,
   per-ticker cooldown (CRITICAL bypasses) and per-event dedupe (`SET NX`), records each attempt in `notifications`, retries failures with backoff (3 attempts).
7. Redis pub/sub `sp:live` → SSE `/api/stream` → the browser invalidates its queries, so new rows appear without polling.

## MongoDB collections

`announcements`, `events`, `analyses`, `watchlist`, `notifications`, `source_health`, `collector_state`, `settings`, `dead_letters`.
Indexes are in `backend/database/mongo.py` (unique dedupe key and event fingerprint, text index, compound indexes for the terminal filters).

## Timestamps

`published_at` (from the source, may be null, never guessed), `detected_at`, `processed_at`, `notified_at`: UTC, timezone-aware.
NSE/BSE report IST without an offset; the parser attaches `Asia/Kolkata` explicitly and refuses to guess when a format is unknown.
The UI converts to the timezone in Settings.

## Failure behaviour

| Failure | Behaviour |
|---|---|
| NSE/BSE/SEC unreachable or blocked | Source marked degraded then down with the last error; other collectors continue; shown on the dashboard |
| Ollama down / model missing | Queue pauses with backoff, announcements stay stored, keyword-CRITICAL still alerts, dashboard says so |
| Invalid AI JSON | Retried with feedback, then dead-lettered |
| Malformed or scanned PDF | Extraction never raises; OCR fallback; falls back to the feed text and records the reason |
| Redis down | Collectors keep storing; announcements re-queued later; rate limiter fails open |
| MongoDB down | Services retry; API health reports `down` instead of crashing |
| Telegram / SMTP failure | Recorded with a sanitised error, retried with backoff, visible in the Notification center with a manual retry |
| Container restart | Streams use AOF + consumer groups; MongoDB and Redis data are in volumes |
