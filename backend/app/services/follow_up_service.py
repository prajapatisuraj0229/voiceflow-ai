"""Durable follow-up sequence enrollment, quiet-hours check, and suppression service."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import status
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import AppError, ConflictError, NotFoundError
from app.models import (
    Conversation,
    FollowUpEnrollment,
    FollowUpJob,
    FollowUpSequence,
    FollowUpSequenceStep,
    Lead,
)
from app.services.activity_service import record_lead_activity
from app.utils.datetime_utils import utc_now


def is_within_quiet_hours(
    *,
    dt_utc: datetime,
    customer_timezone: str,
    quiet_start_hour: int,
    quiet_end_hour: int,
) -> bool:
    """Return True if local time falls in configured quiet hours (e.g. 20:00–09:00)."""
    local_hour = dt_utc.astimezone(ZoneInfo(customer_timezone)).hour
    if quiet_start_hour > quiet_end_hour:
        return local_hour >= quiet_start_hour or local_hour < quiet_end_hour
    return quiet_start_hour <= local_hour < quiet_end_hour


class FollowUpService:
    """Manages finite, consent-gated, deduplicated follow-up sequences."""

    def __init__(self, session: Session, settings: Settings) -> None:
        self.session = session
        self.settings = settings

    def enroll_lead(
        self,
        *,
        lead_id: uuid.UUID,
        sequence_id: uuid.UUID,
    ) -> FollowUpEnrollment:
        lead = self.session.get(Lead, lead_id)
        if lead is None:
            raise NotFoundError(f"Lead {lead_id} was not found.")
        sequence = self.session.get(FollowUpSequence, sequence_id)
        if sequence is None:
            raise NotFoundError(f"Follow-up sequence {sequence_id} was not found.")
        if not sequence.enabled:
            raise AppError(
                "Follow-up sequence is disabled.",
                status_code=status.HTTP_403_FORBIDDEN,
                error_code="sequence_disabled",
            )
        if lead.opted_out:
            raise AppError(
                "Cannot enroll an opted-out lead.",
                status_code=status.HTTP_403_FORBIDDEN,
                error_code="lead_opted_out",
            )
        if not lead.outreach_consent:
            raise AppError(
                "Outreach consent is required for follow-up enrollment.",
                status_code=status.HTTP_403_FORBIDDEN,
                error_code="consent_required",
            )

        human_active = self.session.execute(
            select(Conversation.id).where(
                Conversation.lead_id == lead.id,
                Conversation.human_controlled.is_(True),
            )
        ).first()
        if human_active is not None:
            raise ConflictError("Cannot enroll lead while conversation is under human control.")

        first_step = self.session.execute(
            select(FollowUpSequenceStep)
            .where(FollowUpSequenceStep.sequence_id == sequence.id)
            .order_by(FollowUpSequenceStep.step_order.asc())
            .limit(1)
        ).scalar_one_or_none()
        now = utc_now()
        first_run = (now + timedelta(minutes=first_step.delay_minutes)) if first_step else None

        insert_stmt = (
            pg_insert(FollowUpEnrollment)
            .values(
                lead_id=lead.id,
                sequence_id=sequence.id,
                current_step=0,
                execution_version=1,
                status="active",
                next_execution_at=first_run,
            )
            .on_conflict_do_nothing(constraint="uq_followup_lead_sequence")
            .returning(FollowUpEnrollment.id)
        )
        inserted_id = self.session.execute(insert_stmt).scalar_one_or_none()
        enrollment = self.session.execute(
            select(FollowUpEnrollment).where(
                FollowUpEnrollment.lead_id == lead.id,
                FollowUpEnrollment.sequence_id == sequence.id,
            )
        ).scalar_one()

        if inserted_id is not None and first_step is not None and first_run is not None:
            job_stmt = (
                pg_insert(FollowUpJob)
                .values(
                    enrollment_id=enrollment.id,
                    sequence_step_id=first_step.id,
                    execution_version=enrollment.execution_version,
                    status="scheduled",
                    scheduled_for=first_run,
                )
                .on_conflict_do_nothing(constraint="uq_followup_job_logical_op")
            )
            self.session.execute(job_stmt)
            record_lead_activity(
                self.session,
                lead_id=lead.id,
                event_type="FollowUpScheduled",
                source="follow_up_engine",
                operation_id=str(enrollment.id),
                description=f"Enrolled in sequence '{sequence.name}'.",
            )
        self.session.commit()
        self.session.refresh(enrollment)
        return enrollment

    def pause_enrollment(self, enrollment_id: uuid.UUID) -> FollowUpEnrollment:
        enrollment = self.session.get(FollowUpEnrollment, enrollment_id)
        if enrollment is None:
            raise NotFoundError(f"Enrollment {enrollment_id} was not found.")
        enrollment.status = "paused"
        self.session.commit()
        return enrollment

    def resume_enrollment(self, enrollment_id: uuid.UUID) -> FollowUpEnrollment:
        enrollment = self.session.get(FollowUpEnrollment, enrollment_id)
        if enrollment is None:
            raise NotFoundError(f"Enrollment {enrollment_id} was not found.")
        lead = self.session.get(Lead, enrollment.lead_id)
        if lead is None or lead.opted_out or not lead.outreach_consent:
            raise AppError(
                "Cannot resume enrollment: lead lacks consent or has opted out.",
                status_code=status.HTTP_403_FORBIDDEN,
                error_code="consent_required",
            )
        enrollment.status = "active"
        enrollment.execution_version += 1
        self.session.commit()
        return enrollment

    def cancel_enrollment(
        self,
        enrollment_id: uuid.UUID,
        *,
        reason: str = "canceled_by_operator",
    ) -> FollowUpEnrollment:
        enrollment = self.session.get(FollowUpEnrollment, enrollment_id)
        if enrollment is None:
            raise NotFoundError(f"Enrollment {enrollment_id} was not found.")
        enrollment.status = "canceled"
        enrollment.cancellation_reason = reason
        enrollment.next_execution_at = None
        record_lead_activity(
            self.session,
            lead_id=enrollment.lead_id,
            event_type="FollowUpCanceled",
            source="follow_up_engine",
            operation_id=str(enrollment.id),
            description=f"Follow-up enrollment canceled: {reason}.",
        )
        self.session.commit()
        return enrollment
