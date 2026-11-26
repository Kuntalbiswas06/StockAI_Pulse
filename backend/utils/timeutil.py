"""UTC time helpers. All stored timestamps are timezone-aware UTC."""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def to_utc(dt: datetime | None) -> datetime | None:
    """Normalise to UTC. Naive datetimes are rejected (we never guess a timezone)."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        raise ValueError("naive datetime: attach a timezone at the parsing site")
    return dt.astimezone(timezone.utc)


def parse_local(dt: datetime, tz_name: str) -> datetime:
    """Attach a known source timezone (e.g. NSE/BSE publish in IST) then convert to UTC."""
    return dt.replace(tzinfo=ZoneInfo(tz_name)).astimezone(timezone.utc)


def for_display(dt: datetime | None, tz_name: str) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)  # Mongo returns naive UTC
    return dt.astimezone(ZoneInfo(tz_name)).isoformat()
