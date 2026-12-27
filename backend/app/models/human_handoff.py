"""Durable human handoff / representative task model (extended for Phase 4)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, Enum, ForeignKey, Index, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin
from app.models.enums import HandoffPriority, HandoffStatus


def _pg_enum(enum_cls: type, name: str) -> Enum:
    return Enum(
        enum_cls,
        name=name,
        values_callable=lambda members: [m.value for m in members],
        validate_strings=True,
    )


class HumanHandoff(TimestampMixin, Base):
    """Persists an escalation task when automated handling pauses."""

    __tablename__ = "human_handoffs"
    __table_args__ = (
        Index("ix_human_handoffs_conversation_status", "conversation_id", "status"),
        Index("ix_human_handoffs_lead_created", "lead_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("conversations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    lead_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("leads.id", ondelete="RESTRICT"),
        nullable=False,
    )
    task_category: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        default="general_review",
        server_default="general_review",
    )
    reason: Mapped[str] = mapped_column(String(200), nullable=False)
    priority: Mapped[HandoffPriority] = mapped_column(
        _pg_enum(HandoffPriority, "handoff_priority"),
        nullable=False,
        default=HandoffPriority.NORMAL,
        server_default=HandoffPriority.NORMAL.value,
    )
    status: Mapped[HandoffStatus] = mapped_column(
        _pg_enum(HandoffStatus, "handoff_status"),
        nullable=False,
        default=HandoffStatus.OPEN,
        server_default=HandoffStatus.OPEN.value,
    )
    assigned_to: Mapped[str | None] = mapped_column(String(128), nullable=True)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolution_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    summary_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
