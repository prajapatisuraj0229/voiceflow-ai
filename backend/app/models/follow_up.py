"""Automated follow-up sequence, step, enrollment, and durable job models."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class FollowUpSequence(TimestampMixin, Base):
    __tablename__ = "follow_up_sequences"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(120), nullable=False, unique=True)
    trigger_condition: Mapped[str] = mapped_column(String(100), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    max_duration_days: Mapped[int] = mapped_column(Integer, nullable=False, default=14)
    max_steps: Mapped[int] = mapped_column(Integer, nullable=False, default=3)


class FollowUpSequenceStep(Base):
    __tablename__ = "follow_up_sequence_steps"
    __table_args__ = (
        UniqueConstraint("sequence_id", "step_order", name="uq_followup_step_order"),
        CheckConstraint("delay_minutes >= 0", name="delay_non_negative"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    sequence_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("follow_up_sequences.id", ondelete="CASCADE"),
        nullable=False,
    )
    step_order: Mapped[int] = mapped_column(Integer, nullable=False)
    delay_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=1440)
    channel: Mapped[str] = mapped_column(String(32), nullable=False, default="sms")
    message_template: Mapped[str] = mapped_column(Text, nullable=False)
    requires_consent: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class FollowUpEnrollment(TimestampMixin, Base):
    __tablename__ = "follow_up_enrollments"
    __table_args__ = (
        UniqueConstraint("lead_id", "sequence_id", name="uq_followup_lead_sequence"),
        Index("ix_followup_enrollments_status_next", "status", "next_execution_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    lead_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("leads.id", ondelete="RESTRICT"),
        nullable=False,
    )
    sequence_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("follow_up_sequences.id", ondelete="RESTRICT"),
        nullable=False,
    )
    current_step: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    execution_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    # "active" | "paused" | "completed" | "canceled"
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")
    next_execution_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    cancellation_reason: Mapped[str | None] = mapped_column(String(200), nullable=True)


class FollowUpJob(TimestampMixin, Base):
    """Unique logical follow-up execution: enrollment_id + step_id + execution_version."""

    __tablename__ = "follow_up_jobs"
    __table_args__ = (
        UniqueConstraint(
            "enrollment_id",
            "sequence_step_id",
            "execution_version",
            name="uq_followup_job_logical_op",
        ),
        Index("ix_followup_jobs_status_scheduled", "status", "scheduled_for"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    enrollment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("follow_up_enrollments.id", ondelete="CASCADE"),
        nullable=False,
    )
    sequence_step_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("follow_up_sequence_steps.id", ondelete="CASCADE"),
        nullable=False,
    )
    execution_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="scheduled")
    scheduled_for: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    outbound_message_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        nullable=True,
    )
    skip_or_cancel_reason: Mapped[str | None] = mapped_column(String(200), nullable=True)
