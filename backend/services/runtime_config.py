"""Runtime configuration = environment defaults overridden by values saved from the Settings page.

Secrets (Telegram token, SMTP password) are encrypted with Fernet (SECRETS_ENCRYPTION_KEY) before they are
stored in MongoDB, and are never returned by the API - only a boolean `configured` flag.
"""
import copy
from typing import Any

from cryptography.fernet import Fernet, InvalidToken

from config.settings import get_settings

SECRET_FIELDS = ("telegram_bot_token", "telegram_chat_id", "smtp_username", "smtp_password")


def defaults() -> dict[str, Any]:
    s = get_settings()
    return {
        "ai": {"model": s.ollama_model, "temperature": s.ollama_temperature, "num_ctx": s.ollama_num_ctx,
               "num_gpu": s.ollama_num_gpu, "timeout_seconds": s.ollama_timeout_seconds,
               "max_retries": s.ollama_max_retries, "max_doc_chars": s.max_doc_chars},
        "notifications": {
            "telegram_enabled": True, "email_enabled": True,
            "min_importance": "HIGH",             # notify non-watchlist news at/above this level
            "watchlist_all": True,                # every watchlist announcement
            "notify_positive": True, "notify_negative": True, "notify_neutral": False,
            "quiet_hours": {"enabled": False, "start": "23:00", "end": "07:00", "critical_bypass": True},
            "cooldown_minutes": 30,               # per ticker, CRITICAL bypasses
            "daily_summary": {"enabled": True, "time": "08:30"},
            "smtp_host": s.smtp_host, "smtp_port": s.smtp_port, "email_from": s.email_from, "email_to": s.email_to,
        },
        "collectors": {"sec_poll_seconds": s.sec_poll_seconds, "nse_poll_seconds": s.nse_poll_seconds,
                       "bse_poll_seconds": s.bse_poll_seconds, "rss_poll_seconds": s.rss_poll_seconds,
                       "nse_enabled": True, "bse_enabled": True, "sec_enabled": True, "rss_enabled": True},
        "importance_rules": {},                  # optional {"Dividend": "LOW"} overrides of the rule floors
        "timezone": s.display_timezone,
        "retention_days": 365,
    }


def _merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


async def get_runtime(db) -> dict[str, Any]:
    doc = await db["settings"].find_one({"key": "runtime"})
    return _merge(defaults(), (doc or {}).get("value", {}))


async def save_runtime(db, patch: dict[str, Any]) -> dict[str, Any]:
    current = (await db["settings"].find_one({"key": "runtime"}) or {}).get("value", {})
    merged = _merge(current, patch)
    await db["settings"].update_one({"key": "runtime"}, {"$set": {"value": merged}}, upsert=True)
    return await get_runtime(db)


# ---------------- secrets -------------------------------------------------
def _fernet() -> Fernet | None:
    key = get_settings().secrets_encryption_key
    if not key:
        return None
    try:
        return Fernet(key.encode())
    except ValueError:
        return None


def encryption_available() -> bool:
    return _fernet() is not None


async def save_secrets(db, values: dict[str, str]) -> None:
    f = _fernet()
    if f is None:
        raise RuntimeError("SECRETS_ENCRYPTION_KEY is not set (or invalid); set secrets in .env instead")
    doc = (await db["settings"].find_one({"key": "secrets"}) or {}).get("value", {})
    for k, v in values.items():
        if k not in SECRET_FIELDS:
            continue
        if v == "":
            doc.pop(k, None)
        else:
            doc[k] = f.encrypt(v.encode()).decode()
    await db["settings"].update_one({"key": "secrets"}, {"$set": {"value": doc}}, upsert=True)


async def get_secret(db, name: str) -> str:
    """UI-saved (encrypted) value wins over the environment value."""
    doc = (await db["settings"].find_one({"key": "secrets"}) or {}).get("value", {})
    f = _fernet()
    if name in doc and f is not None:
        try:
            return f.decrypt(doc[name].encode()).decode()
        except InvalidToken:
            pass
    return str(getattr(get_settings(), name, "") or "")


async def secrets_status(db) -> dict[str, bool]:
    return {n: bool(await get_secret(db, n)) for n in SECRET_FIELDS}
