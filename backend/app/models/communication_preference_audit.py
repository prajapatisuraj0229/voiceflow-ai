"""Audit log of lead communication preference (consent / opt-out) changes."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.utils.datetime_utils import utc_now


class CommunicationPreferenceAudit(Base):
    """Immutable audit record for opt-out and authorized consent transitions."""

    __tablename__ = "communication_preference_audits"
    __table_args__ = (Index("ix_comm_pref_audits_lead_created", "lead_id", "created_at"),)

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
    previous_consent: Mapped[bool] = mapped_column(Boolean, nullable=False)
    new_consent: Mapped[bool] = mapped_column(Boolean, nullable=False)
    previous_opted_out: Mapped[bool] = mapped_column(Boolean, nullable=False)
    new_opted_out: Mapped[bool] = mapped_column(Boolean, nullable=False)
    source: Mapped[str] = mapped_column(String(100), nullable=False)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        server_default=func.now(),
    )
