"""Calendar provider abstraction (local PostgreSQL baseline + optional Google Calendar)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class TimeSlot:
    start_at_utc: datetime
    end_at_utc: datetime
    resource_id: str
    agency_timezone: str
    display_start_local: str
    display_start_customer: str
    customer_timezone: str
