"""Call model (normalized replacement for the legacy Prisma calls table)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin
from app.models.enums import CallDirection, CallStatus

if TYPE_CHECKING:
    from app.models.lead import Lead


def _pg_enum(enum_cls: type, name: str) -> Enum:
    return Enum(
        enum_cls,
        name=name,
        values_callable=lambda members: [m.value for m in members],
        validate_strings=True,
    )


class Call(TimestampMixin, Base):
    """Voice call record associated with a lead."""

    __tablename__ = "calls"
    __table_args__ = (
        UniqueConstraint("provider", "provider_call_id", name="uq_calls_provider_call_id"),
        CheckConstraint(
            "duration_seconds IS NULL OR duration_seconds >= 0",
            name="duration_non_negative",
        ),
        CheckConstraint(
            "completed_at IS NULL OR started_at IS NULL OR completed_at >= started_at",
            name="completed_after_started",
        ),
        CheckConstraint("ivr_attempts >= 0", name="ivr_attempts_non_negative"),
        Index("ix_calls_lead_created", "lead_id", "created_at"),
        Index("ix_calls_status", "status"),
        Index("ix_calls_is_simulated", "is_simulated"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    lead_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("leads.id", ondelete="RESTRICT"),
        nullable=False,
    )
    provider: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="mock",
        server_default="mock",
    )
    provider_call_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    direction: Mapped[CallDirection] = mapped_column(
        _pg_enum(CallDirection, "call_direction"),
        nullable=False,
    )
    status: Mapped[CallStatus] = mapped_column(
        _pg_enum(CallStatus, "call_status"),
        nullable=False,
        default=CallStatus.QUEUED,
        server_default=CallStatus.QUEUED.value,
    )
    purpose: Mapped[str | None] = mapped_column(String(200), nullable=True)
    is_simulated: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default="false",
    )
    duration_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ivr_selection: Mapped[str | None] = mapped_column(String(16), nullable=True)
    ivr_attempts: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default="0",
    )
    failure_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    failure_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default="{}",
    )

    lead: Mapped[Lead] = relationship(back_populates="calls")
