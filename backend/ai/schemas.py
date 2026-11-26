"""Strict schema for AI output. Anything that fails validation is rejected and retried."""
from typing import Literal

from pydantic import BaseModel, Field, field_validator

Sentiment = Literal["STRONGLY_POSITIVE", "POSITIVE", "NEUTRAL", "NEGATIVE", "STRONGLY_NEGATIVE", "UNCERTAIN"]
Importance = Literal["CRITICAL", "HIGH", "MEDIUM", "LOW"]
Horizon = Literal["IMMEDIATE", "SHORT_TERM", "MEDIUM_TERM", "LONG_TERM", "UNCLEAR"]
Reliability = Literal["OFFICIAL", "REPUTABLE_MEDIA", "UNVERIFIED"]
Impact = Literal["POTENTIALLY_SIGNIFICANT", "MODERATE", "MINOR", "UNCLEAR"]

IMPORTANCE_RANK = {"LOW": 0, "MEDIUM": 1, "HIGH": 2, "CRITICAL": 3}


class FinancialFigure(BaseModel):
    metric: str                       # e.g. "Net profit", "Contract value"
    value: str                        # verbatim figure as written in the source, e.g. "Rs 1,250 crore"
    period: str | None = None         # e.g. "Q2 FY26"
    change: str | None = None         # e.g. "+12% YoY"


class AIAnalysis(BaseModel):
    company: str | None = None
    ticker: str | None = None
    event_type: str = Field(min_length=2, max_length=120)
    sentiment: Sentiment
    importance: Importance
    confidence: float = Field(ge=0.0, le=1.0)
    summary: str = Field(min_length=5, max_length=1200)
    reasoning: str = Field(default="", max_length=1500)
    key_developments: list[str] = Field(default_factory=list, max_length=10)
    financial_figures: list[FinancialFigure] = Field(default_factory=list, max_length=20)
    potential_opportunities: list[str] = Field(default_factory=list, max_length=8)
    potential_risks: list[str] = Field(default_factory=list, max_length=8)
    affected_sectors: list[str] = Field(default_factory=list, max_length=8)
    time_horizon: Horizon = "UNCLEAR"
    source_reliability: Reliability = "UNVERIFIED"
    market_impact_assessment: Impact = "UNCLEAR"
    investigate_next: list[str] = Field(default_factory=list, max_length=6)
    requires_human_review: bool = False

    @field_validator("sentiment", "importance", "time_horizon", "source_reliability", "market_impact_assessment", mode="before")
    @classmethod
    def _norm_enum(cls, v):
        return v.strip().upper().replace(" ", "_").replace("-", "_") if isinstance(v, str) else v

    @field_validator("confidence", mode="before")
    @classmethod
    def _pct(cls, v):
        if isinstance(v, str):
            v = float(v.strip().rstrip("%"))
        if isinstance(v, (int, float)) and v > 1:
            v = v / 100.0
        return v
