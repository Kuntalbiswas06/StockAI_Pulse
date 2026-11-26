# Troubleshooting

**Dashboard shows "Backend unreachable"** - `docker compose ps`; look for an unhealthy `backend`; `docker compose logs backend`.

**`.env` errors on `docker compose up`** - Run `scripts/setup.ps1` first. `MONGO_INITDB_ROOT_PASSWORD` and `REDIS_PASSWORD` must be set. If you change the Mongo password after the first start, either keep the old one or remove the volume (`docker compose down -v`, loses data).

**Ollama "model not installed"** - `docker compose run --rm ollama-init`. Check `docker compose exec ollama ollama list`. The model name in Settings must match.

**Ollama does not use the GPU** - Update the NVIDIA driver; in PowerShell run `docker run --rm --gpus all nvidia/cuda:12.4.1-base-ubuntu22.04 nvidia-smi`. If that fails, GPU passthrough is not working in Docker Desktop; use CPU mode (`COMPOSE_FILE=docker-compose.yml`, `OLLAMA_NUM_GPU=0`). If you see out-of-memory errors, lower `OLLAMA_NUM_CTX` to 2048 or use a smaller model.

**Analysis is slow** - Check `docker compose logs ai-worker` for per-item latency. Reduce text per chunk (Settings → "Text sent per chunk") or use a smaller model. The queue count on the dashboard shows the backlog; collection is unaffected.

**NSE collector degraded with HTTP 403 / non-JSON** - NSE blocks automated clients intermittently and has no official free API. The collector backs off exponentially. Do not lower the interval. If it stays down, run `verify_sources.py`; the base URL is configurable with `NSE_BASE_URL`. See DATA_SOURCES.md.

**BSE returns rows but none parsed** - The undocumented endpoint changed field names. Share the `verify_sources.py` output.

**SEC returns 403** - `SEC_USER_AGENT` must contain a real name and email. Keep `SEC_MAX_RPS` at 5 or below.

**Telegram test fails** - "chat not found": send a message to the bot first. "Unauthorized": wrong token. Errors never include the token.

**Gmail "authentication failed"** - Use an App Password (needs 2-Step Verification), not your account password. Port 587 (STARTTLS) or 465 (SSL).

**Saving credentials in Settings returns 400** - Set `SECRETS_ENCRYPTION_KEY` in `.env` (see README) or keep the credentials in `.env`.

**No notifications arrive** - Notification center → Skipped explains why (threshold, neutral disabled, cooldown, duplicate event). Quiet hours show as "Held".

**Windows: containers use too much RAM** - Cap WSL in `%UserProfile%\.wslconfig` (`[wsl2]` / `memory=10GB`), then `wsl --shutdown`.

**Restore a backup** - Stop workers, `sh scripts/restore_mongo.sh <file>`, start workers.
