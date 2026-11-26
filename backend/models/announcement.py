"""Normalized announcement schema produced by every collector."""
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

Market = Literal["IN", "US", "GLOBAL"]
Exchange = Literal["NSE", "BSE", "NYSE", "NASDAQ", "SEC", "NEWS"]


class RawAnnouncement(BaseModel):
    """What a collector hands to the ingest pipeline. Timestamps are UTC-aware or None.

    published_at is None when the source gives no trustworthy publication time:
    we never fabricate it (the UI shows "not provided by source").
    """

    source: str                       # collector name, e.g. "nse", "bse", "sec", "rss:economic-times"
    source_id: str                    # stable id within the source (seq id, accession no, link)
    market: Market
    exchange: Exchange
    company: str | None = None
    ticker: str | None = None         # NSE symbol / US ticker; BSE uses security_code
    security_code: str | None = None  # BSE scrip code
    cik: str | None = None            # SEC
    category: str | None = None       # source-native category (e.g. "8-K", "Outcome of Board Meeting")
    headline: str
    body_text: str | None = None
    url: str | None = None            # original announcement URL (always preserved)
    document_urls: list[str] = Field(default_factory=list)
    published_at: datetime | None = None
    raw: dict[str, Any] = Field(default_factory=dict)

    @field_validator("published_at")
    @classmethod
    def _tz_required(cls, v: datetime | None) -> datetime | None:
        if v is not None and v.tzinfo is None:
            raise ValueError("published_at must be timezone-aware")
        return v

    @field_validator("headline")
    @classmethod
    def _headline(cls, v: str) -> str:
        v = " ".join(v.split())
        if not v:
            raise ValueError("empty headline")
        return v[:1000]

    @property
    def family(self) -> str:
        return self.source.split(":")[0]
