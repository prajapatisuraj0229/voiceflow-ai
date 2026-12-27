"""Auditable lead activity timeline recording helper."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.models.lead_activity_event import LeadActivityEvent
from app.utils.redaction import redact_value


def record_lead_activity(
    session: Session,
    *,
    lead_id: uuid.UUID,
    event_type: str,
    source: str,
    description: str,
    operation_id: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> LeadActivityEvent:
    event = LeadActivityEvent(
        lead_id=lead_id,
        event_type=event_type,
        source=source,
        operation_id=operation_id,
        description=description,
        sanitized_metadata=redact_value(metadata or {}),
    )
    session.add(event)
    return event
