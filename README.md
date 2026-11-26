# StockPulse AI

Self-hosted stock-market intelligence terminal. It watches NSE, BSE, SEC EDGAR and financial RSS feeds, reads
announcements (including PDFs), analyses them with a **local** Ollama model, stores everything in MongoDB, and
alerts you on Telegram and Gmail. No paid API is required anywhere.

> AI output is interpretation of the source text. It is **not** investment advice, a trading signal, or a price
> prediction. Every analysis links back to the original filing.

## What is verified and what is not (read this first)

This project was built and tested in an environment **without Docker, without internet access to the exchanges,
and without a running Ollama**. Be clear about what that means:

| Area | Status |
|---|---|
| Backend logic, API, workers, queue retries/dead-letter, dedup, notification rules, AI validation | Covered by **67 automated tests** (mocked I/O), all passing |
| Full pipeline collector → Redis → AI worker → MongoDB → Telegram (mocked HTTP) | Integration test passes |
| Frontend | TypeScript build passes; all 8 pages were rendered against the real API in headless Chromium at phone / tablet / desktop widths with no horizontal overflow and no console errors |
| `docker compose build/up` | **Not run** (no Docker daemon available). `docker compose config` validates |
| Live NSE / BSE / SEC / RSS collection | **Not run.** SEC uses official feeds; NSE and BSE are best-effort adapters whose field names come from the public website and may need a tweak after your first live run |
| Real Ollama inference with `qwen3:4b` | **Not run.** The client, JSON validation and retry logic are tested with a fake model |
| Real Telegram / Gmail delivery | **Not run** (HTTP and SMTP are mocked) |

So the first thing to do on your PC is the **source check** below. It tells you honestly which sources work.

## Requirements (Windows 11)

- Docker Desktop with the WSL2 backend (Settings → General → "Use the WSL 2 based engine")
- For GPU: an up-to-date NVIDIA driver on Windows (RTX 4050 6 GB is supported through WSL2; no CUDA install inside WSL needed)
- 16 GB RAM is enough. Limits used: MongoDB 1 GB (0.5 GB cache), Redis 320 MB, Ollama 6 GB, backend 512 MB, workers 256 MB to 1 GB
- Docker Desktop → Settings → Resources → WSL integration. If WSL is capped, create `%UserProfile%\.wslconfig` with `[wsl2]` and `memory=10GB`

## Quick start

```powershell
# 1. In the project folder
powershell -ExecutionPolicy Bypass -File scripts/setup.ps1     # creates .env with random secrets (macOS/Linux: sh scripts/setup.sh)
notepad .env                                                    # set SEC_USER_AGENT to "YourApp your-name your@email.com"

# 2. Build and start everything
docker compose up -d --build

# 3. Pull the AI model (once; ~2.5 GB)
docker compose run --rm ollama-init

# 4. Open the terminal
start http://localhost:3000        # API docs: http://localhost:8000/docs  (send the X-API-Key from .env)
```

### Check the data sources first

```powershell
docker compose run --rm backend python /app/scripts/verify_sources.py
```

It fetches once from SEC, NSE, BSE and the RSS feeds, without touching the database, and prints pass or fail per
source. A failing source is information, not a hidden bug. Send me the output and the adapter gets fixed.
See [docs/DATA_SOURCES.md](docs/DATA_SOURCES.md).

### CPU-only mode

In `.env` set `COMPOSE_FILE=docker-compose.yml` and `OLLAMA_NUM_GPU=0`. A 3B-4B model on CPU takes roughly 20 to 60 seconds
per announcement; collection is never blocked because analysis runs in its own worker.

## Telegram bot

1. In Telegram open **@BotFather** → `/newbot` → copy the token.
2. Send any message to your new bot, then open `https://api.telegram.org/bot<TOKEN>/getUpdates` and copy `chat.id`.
3. Put them in `.env` (`TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`) **or** generate an encryption key and save them in the UI:
   `python -c "from cryptography.fernet import Fernet;print(Fernet.generate_key().decode())"` → `SECRETS_ENCRYPTION_KEY=` in `.env`,
   restart, then Settings → "Save and send Telegram test".

## Gmail

1. Turn on 2-Step Verification for your Google account.
2. Create an **App Password** (Google Account → Security → App passwords).
3. `.env`: `SMTP_USERNAME=you@gmail.com`, `SMTP_PASSWORD=<16-char app password>`, `EMAIL_TO=you@gmail.com` (host `smtp.gmail.com`, port 587).
4. Settings → "Save and send email test".

## Choosing the AI model

Settings → AI model. Any Ollama model works; it must be pulled first (`docker compose exec ollama ollama pull llama3.2:3b`).
For 6 GB VRAM: `qwen3:4b` or `llama3.2:3b` with context 4096 is a good fit. Temperature, context, GPU layers,
timeout and retries are all editable without a restart; the AI worker reads them per announcement.

## Day-to-day

```powershell
docker compose ps                         # status
docker compose logs -f ai-worker          # watch analysis
docker compose stop                       # stop (data is kept in volumes)
docker compose up -d                      # start again
docker compose pull && docker compose up -d --build     # update images and rebuild
sh scripts/backup_mongo.sh                # backup to ./backups
sh scripts/restore_mongo.sh backups/<file>.archive.gz   # restore (stop the workers first)
```

`docker compose down -v` **deletes all data volumes**. Use plain `down` or `stop`.

## How it works

```
NSE / BSE / SEC / RSS → collectors → normalise → dedup → MongoDB (pending) → Redis Stream
        → ai-worker (Ollama) → MongoDB (analysis) → Redis Stream → notification-worker → Telegram / Gmail
                                         ↘ FastAPI (REST + SSE) → React terminal
```

- Collectors and the AI worker are separate containers. A slow or dead model only lengthens the queue.
- Announcements are written to MongoDB **before** queueing; if Redis is down they are re-queued later.
- Four timestamps are kept in UTC: `published_at` (never invented; shown as "not provided by source" when missing), `detected_at`, `processed_at`, `notified_at`.
- The same event from NSE and BSE becomes one event with several sources; you are notified once.
- Full details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), [docs/API.md](docs/API.md), [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md).

## AI guardrails

- Output must pass a strict JSON schema; invalid answers are retried with the validation error fed back, then dead-lettered.
- Financial figures not found verbatim in the source text are **dropped** and the item is flagged for review.
- A rule layer sets minimum importance for bankruptcy, fraud, trading halts etc., and forces routine disclosures to neutral.
- Low confidence downgrades strong sentiment to uncertain. Headline-only inputs cap confidence at 60%.
- If Ollama is down, a keyword-CRITICAL announcement still alerts you, flagged "AI analysis unavailable".

## Security

- All ports bind to `127.0.0.1`. The dashboard is not exposed to your network.
- The API requires `X-API-Key`; the nginx container injects it so the key never ships to the browser.
- Secrets live in `.env` or are Fernet-encrypted in MongoDB, never returned by the API, and redacted from logs.
- Containers run the backend as a non-root user. MongoDB and Redis need passwords and sit on an internal network.
- Respect each source's terms. NSE/BSE collection is deliberately slow (default 60 s). Do not lower the intervals aggressively.

## Develop and test

```powershell
cd backend
pip install -r requirements.txt
python -m pytest -q                # 67 tests, no network, no Docker needed

cd ../frontend
npm install
# frontend/.env.local:  API_KEY=<same as backend>   (the dev proxy injects it)
npm run dev                         # http://localhost:5173, proxies /api to localhost:8000
```

## Not implemented yet (honest list)

- Optional market-data module (prices, charts, volume spikes) from section 14 of the spec: not built. News does not depend on it.
- WhatsApp: intentionally not included (official Business Platform only, as specified).
- A live 24-hour soak test and Docker restart-recovery test need your machine.

## Frontend design
The UI follows the same visual language as the portfolio site: near-black background, Instrument Serif headlines with
orange italic accents, Space Grotesk body text, JetBrains Mono labels, hairline rules, pill buttons with a slide-up fill,
a floating pill nav (full-screen menu on small screens) and a scroll-progress bar. Fonts are self-hosted in
`frontend/public/fonts`. Design tokens live in `frontend/src/index.css` (`@theme`). The backend and API contract are unchanged.
