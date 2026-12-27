"""Operational monitoring response schemas (sanitized, no raw PII/tokens)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict

from app.models.enums import OutboxJobStatus, WebhookProcessingStatus


class WebhookEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    provider: str
    event_type: str
    external_event_id: str
    processing_status: WebhookProcessingStatus
    attempt_count: int
    duplicate_count: int
    last_duplicate_at: datetime | None
    is_simulated: bool
    signature_valid: bool | None
    sanitized_payload: dict[str, Any]
    received_at: datetime
    processed_at: datetime | None


class OutboxJobRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    source_event_id: uuid.UUID | None
    job_type: str
    deduplication_key: str
    status: OutboxJobStatus
    attempt_count: int
    max_attempts: int
    next_attempt_at: datetime
    lease_expires_at: datetime | None
    locked_by: str | None
    is_simulated: bool
    last_error: str | None
    created_at: datetime
    updated_at: datetime
