"""Sentiment helpers: consistency checks between sentiment, confidence and importance."""
from ai.schemas import AIAnalysis

POSITIVE = {"POSITIVE", "STRONGLY_POSITIVE"}
NEGATIVE = {"NEGATIVE", "STRONGLY_NEGATIVE"}


def sentiment_bucket(sentiment: str) -> str:
    if sentiment in POSITIVE:
        return "positive"
    if sentiment in NEGATIVE:
        return "negative"
    return "neutral"


def enforce_consistency(a: AIAnalysis, event_type_rule: str | None) -> list[str]:
    """Downgrade overconfident output. Returns human-readable notes about each adjustment."""
    notes: list[str] = []
    if a.confidence < 0.5 and a.sentiment not in ("NEUTRAL", "UNCERTAIN"):
        notes.append(f"confidence {a.confidence:.2f} too low for {a.sentiment}; set UNCERTAIN")
        a.sentiment = "UNCERTAIN"
        a.requires_human_review = True
    if a.sentiment.startswith("STRONGLY") and a.confidence < 0.7:
        notes.append("strong sentiment demoted: confidence < 0.7")
        a.sentiment = a.sentiment.replace("STRONGLY_", "")
    if event_type_rule == "Routine Disclosure" and a.sentiment != "NEUTRAL":
        notes.append("routine disclosure forced to NEUTRAL")
        a.sentiment = "NEUTRAL"
    return notes
