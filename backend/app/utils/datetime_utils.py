"""UTC timestamp and IANA timezone validation helpers."""

from __future__ import annotations

from datetime import UTC, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def utc_now() -> datetime:
    """Return the current timezone-aware UTC datetime."""
    return datetime.now(UTC)


def ensure_utc(dt: datetime) -> datetime:
    """Normalize a timezone-aware datetime to UTC."""
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError("Datetime must be timezone-aware.")
    return dt.astimezone(UTC)


def validate_timezone_name(tz_name: str) -> str:
    """Validate that a string is a valid IANA timezone identifier."""
    candidate = tz_name.strip()
    if not candidate:
        raise ValueError("Timezone must not be empty.")
    try:
        ZoneInfo(candidate)
    except ZoneInfoNotFoundError as exc:
        raise ValueError(f"Unknown IANA timezone: {candidate!r}") from exc
    return candidate
