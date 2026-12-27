"""Append-only history of normalized call and SMS delivery status callbacks."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, Index, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.utils.datetime_utils import utc_now


class ProviderStatusEvent(Base):
    """Records every distinct provider status transition for audit & debugging.

    Uniqueness uses `(provider, entity_type, event_fingerprint)` rather than
    only `CallSid`/`MessageSid` so distinct lifecycle transitions for the same
    call/message are preserved while exact duplicate deliveries are deduplicated.
    """

    __tablename__ = "provider_status_events"
    __table_args__ = (
        UniqueConstraint(
            "provider",
            "entity_type",
            "event_fingerprint",
            name="uq_provider_status_events_fingerprint",
        ),
        Index(
            "ix_provider_status_events_entity",
            "entity_type",
            "provider_entity_id",
            "received_at",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    provider: Mapped[str] = mapped_column(String(50), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(32), nullable=False)  # "call" | "message"
    provider_entity_id: Mapped[str] = mapped_column(String(128), nullable=False)
    event_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    raw_status: Mapped[str] = mapped_column(String(64), nullable=False)
    normalized_status: Mapped[str] = mapped_column(String(64), nullable=False)
    applied: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    ignored_reason: Mapped[str | None] = mapped_column(String(128), nullable=True)
    duration_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_simulated: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default="false",
    )
    sanitized_metadata: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default="{}",
    )
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        server_default=func.now(),
    )
