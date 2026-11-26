"""Settings page backend. Secrets are write-only: the API reports only whether they are configured."""
import re
from typing import Any, Literal
from zoneinfo import ZoneInfo, available_timezones

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, HttpUrl, field_validator

from api.deps import get_database, require_api_key
from collectors.rss_collector import DEFAULT_FEEDS
from services.runtime_config import encryption_available, get_runtime, save_runtime, save_secrets, secrets_status

router = APIRouter(prefix="/api/settings", tags=["settings"], dependencies=[Depends(require_api_key)])
_HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
IMPORTANCE = Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]


class AISettings(BaseModel):
    model: str | None = Field(None, min_length=1, max_length=80, pattern=r"^[A-Za-z0-9._:/\-]+$")
    temperature: float | None = Field(None, ge=0, le=1.5)
    num_ctx: int | None = Field(None, ge=512, le=32768)
    num_gpu: int | None = Field(None, ge=-1, le=99)
    timeout_seconds: int | None = Field(None, ge=10, le=1800)
    max_retries: int | None = Field(None, ge=0, le=5)
    max_doc_chars: int | None = Field(None, ge=1000, le=60000)


class QuietHours(BaseModel):
    enabled: bool | None = None
    start: str | None = None
    end: str | None = None
    critical_bypass: bool | None = None

    @field_validator("start", "end")
    @classmethod
    def _t(cls, v):
        if v is not None and not _HHMM.match(v):
            raise ValueError("use HH:MM (24h)")
        return v


class DailySummary(BaseModel):
    enabled: bool | None = None
    time: str | None = None

    @field_validator("time")
    @classmethod
    def _t(cls, v):
        if v is not None and not _HHMM.match(v):
            raise ValueError("use HH:MM (24h)")
        return v


class NotificationSettings(BaseModel):
    telegram_enabled: bool | None = None
    email_enabled: bool | None = None
    min_importance: IMPORTANCE | None = None
    watchlist_all: bool | None = None
    notify_positive: bool | None = None
    notify_negative: bool | None = None
    notify_neutral: bool | None = None
    quiet_hours: QuietHours | None = None
    cooldown_minutes: int | None = Field(None, ge=0, le=1440)
    daily_summary: DailySummary | None = None
    smtp_host: str | None = Field(None, max_length=120)
    smtp_port: int | None = Field(None, ge=1, le=65535)
    email_from: str | None = Field(None, max_length=200)
    email_to: str | None = Field(None, max_length=200)


class CollectorSettings(BaseModel):
    sec_poll_seconds: int | None = Field(None, ge=30, le=3600)
    nse_poll_seconds: int | None = Field(None, ge=30, le=3600)
    bse_poll_seconds: int | None = Field(None, ge=30, le=3600)
    rss_poll_seconds: int | None = Field(None, ge=60, le=7200)
    sec_enabled: bool | None = None
    nse_enabled: bool | None = None
    bse_enabled: bool | None = None
    rss_enabled: bool | None = None


class RuntimePatch(BaseModel):
    ai: AISettings | None = None
    notifications: NotificationSettings | None = None
    collectors: CollectorSettings | None = None
    importance_rules: dict[str, IMPORTANCE] | None = None
    timezone: str | None = None
    retention_days: int | None = Field(None, ge=0, le=3650)

    @field_validator("timezone")
    @classmethod
    def _tz(cls, v):
        if v is not None and v not in available_timezones():
            raise ValueError("unknown IANA timezone")
        return v


class SecretsIn(BaseModel):
    telegram_bot_token: str | None = Field(None, max_length=200)
    telegram_chat_id: str | None = Field(None, max_length=60)
    smtp_username: str | None = Field(None, max_length=200)
    smtp_password: str | None = Field(None, max_length=200)


class FeedIn(BaseModel):
    id: str = Field(pattern=r"^[a-z0-9\-]{2,40}$")
    url: HttpUrl
    market: Literal["IN", "US", "GLOBAL"] = "GLOBAL"
    enabled: bool = True


def _prune(d: Any) -> Any:
    if isinstance(d, dict):
        return {k: _prune(v) for k, v in d.items() if v is not None}
    return d


@router.get("")
async def get_settings_view(db=Depends(get_database)) -> dict:
    rt = await get_runtime(db)
    return {**rt, "secrets_configured": await secrets_status(db), "encryption_available": encryption_available()}


@router.put("")
async def update(body: RuntimePatch, db=Depends(get_database)) -> dict:
    patch = _prune(body.model_dump(exclude_unset=True))
    rt = await save_runtime(db, patch)
    return {**rt, "secrets_configured": await secrets_status(db), "encryption_available": encryption_available()}


@router.put("/secrets")
async def update_secrets(body: SecretsIn, db=Depends(get_database)) -> dict:
    values = {k: v.strip() for k, v in body.model_dump(exclude_unset=True).items() if v is not None}
    try:
        await save_secrets(db, values)
    except RuntimeError as exc:
        raise HTTPException(400, str(exc)) from None
    return {"secrets_configured": await secrets_status(db)}


@router.get("/rss")
async def get_rss(db=Depends(get_database)) -> dict:
    doc = await db["settings"].find_one({"key": "rss_sources"})
    return {"items": doc["value"] if doc else DEFAULT_FEEDS, "is_default": doc is None}


@router.put("/rss")
async def put_rss(feeds: list[FeedIn], db=Depends(get_database)) -> dict:
    if len({f.id for f in feeds}) != len(feeds):
        raise HTTPException(422, "feed ids must be unique")
    value = [{**f.model_dump(), "url": str(f.url)} for f in feeds]
    await db["settings"].update_one({"key": "rss_sources"}, {"$set": {"value": value}}, upsert=True)
    return {"items": value}


@router.get("/timezones")
async def timezones() -> dict:
    common = ["Asia/Kolkata", "America/New_York", "America/Chicago", "America/Los_Angeles", "Europe/London", "Europe/Berlin", "Asia/Singapore", "Asia/Tokyo", "Australia/Sydney", "UTC"]
    return {"items": common}
