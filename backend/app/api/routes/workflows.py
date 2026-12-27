"""Workflow monitoring and follow-up sequence endpoints."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.dependencies import get_db_session
from app.core.config import Settings, get_settings
from app.models import (
    Appointment,
    AppointmentStatus,
    CrmSyncRecord,
    CrmSyncStatus,
    FollowUpEnrollment,
    FollowUpJob,
    FollowUpSequence,
    HandoffStatus,
    HumanHandoff,
    LeadQualification,
    LeadQualificationDecision,
    OutboxJob,
    OutboxJobStatus,
)
from app.services.follow_up_service import FollowUpService

router = APIRouter(tags=["workflows-and-followups"])


class EnrollRequest(BaseModel):
    lead_id: uuid.UUID
    sequence_id: uuid.UUID


class CancelRequest(BaseModel):
    reason: str = Field(default="canceled_by_operator", max_length=200)


@router.get("/workflows/status", summary="Real DB-backed end-to-end workflow counts")
def workflow_status(session: Session = Depends(get_db_session)) -> dict[str, Any]:
    return {
        "qualified_leads": session.execute(
            select(func.count(LeadQualification.id)).where(
                LeadQualification.status == LeadQualificationDecision.QUALIFIED
            )
        ).scalar_one(),
        "crm_sync_pending": session.execute(
            select(func.count(CrmSyncRecord.id)).where(
                CrmSyncRecord.sync_status == CrmSyncStatus.PENDING
            )
        ).scalar_one(),
        "crm_sync_synced": session.execute(
            select(func.count(CrmSyncRecord.id)).where(
                CrmSyncRecord.sync_status == CrmSyncStatus.SYNCED
            )
        ).scalar_one(),
        "crm_sync_failed": session.execute(
            select(func.count(CrmSyncRecord.id)).where(
                CrmSyncRecord.sync_status.in_([CrmSyncStatus.FAILED, CrmSyncStatus.CONFLICT])
            )
        ).scalar_one(),
        "confirmed_appointments": session.execute(
            select(func.count(Appointment.id)).where(
                Appointment.status == AppointmentStatus.CONFIRMED
            )
        ).scalar_one(),
        "active_enrollments": session.execute(
            select(func.count(FollowUpEnrollment.id)).where(FollowUpEnrollment.status == "active")
        ).scalar_one(),
        "paused_enrollments": session.execute(
            select(func.count(FollowUpEnrollment.id)).where(FollowUpEnrollment.status == "paused")
        ).scalar_one(),
        "canceled_enrollments": session.execute(
            select(func.count(FollowUpEnrollment.id)).where(FollowUpEnrollment.status == "canceled")
        ).scalar_one(),
        "pending_handoffs": session.execute(
            select(func.count(HumanHandoff.id)).where(
                HumanHandoff.status.in_([HandoffStatus.OPEN, HandoffStatus.IN_REVIEW])
            )
        ).scalar_one(),
    }


@router.get("/workflows/failures", summary="List failed/dead-letter jobs and CRM sync failures")
def workflow_failures(
    limit: int = Query(default=20, ge=1, le=100),
    session: Session = Depends(get_db_session),
) -> dict[str, Any]:
    failed_jobs = list(
        session.execute(
            select(OutboxJob)
            .where(OutboxJob.status.in_([OutboxJobStatus.FAILED, OutboxJobStatus.DEAD_LETTER]))
            .order_by(OutboxJob.updated_at.desc())
            .limit(limit)
        )
        .scalars()
        .all()
    )
    failed_crm = list(
        session.execute(
            select(CrmSyncRecord)
            .where(CrmSyncRecord.sync_status.in_([CrmSyncStatus.FAILED, CrmSyncStatus.CONFLICT]))
            .order_by(CrmSyncRecord.updated_at.desc())
            .limit(limit)
        )
        .scalars()
        .all()
    )
    return {
        "failed_outbox_jobs": [
            {
                "id": str(j.id),
                "job_type": j.job_type,
                "status": j.status.value,
                "attempt_count": j.attempt_count,
                "last_error": j.last_error,
            }
            for j in failed_jobs
        ],
        "failed_crm_syncs": [
            {
                "id": str(c.id),
                "lead_id": str(c.lead_id),
                "provider": c.provider,
                "status": c.sync_status.value,
                "attempt_count": c.attempt_count,
                "last_error": c.last_error,
            }
            for c in failed_crm
        ],
    }


@router.get("/follow-ups/sequences", summary="List follow-up sequences")
def list_sequences(session: Session = Depends(get_db_session)) -> dict[str, Any]:
    rows = list(session.execute(select(FollowUpSequence)).scalars().all())
    return {
        "items": [
            {
                "id": str(s.id),
                "name": s.name,
                "trigger_condition": s.trigger_condition,
                "enabled": s.enabled,
                "max_duration_days": s.max_duration_days,
                "max_steps": s.max_steps,
            }
            for s in rows
        ]
    }


@router.get("/follow-ups/enrollments", summary="List follow-up enrollments")
def list_enrollments(session: Session = Depends(get_db_session)) -> dict[str, Any]:
    rows = list(session.execute(select(FollowUpEnrollment)).scalars().all())
    return {
        "items": [
            {
                "id": str(e.id),
                "lead_id": str(e.lead_id),
                "sequence_id": str(e.sequence_id),
                "current_step": e.current_step,
                "execution_version": e.execution_version,
                "status": e.status,
                "next_execution_at": e.next_execution_at.isoformat()
                if e.next_execution_at
                else None,
                "cancellation_reason": e.cancellation_reason,
            }
            for e in rows
        ]
    }


@router.get("/follow-ups/jobs", summary="List scheduled follow-up jobs")
def list_follow_up_jobs(session: Session = Depends(get_db_session)) -> dict[str, Any]:
    rows = list(session.execute(select(FollowUpJob)).scalars().all())
    return {
        "items": [
            {
                "id": str(j.id),
                "enrollment_id": str(j.enrollment_id),
                "sequence_step_id": str(j.sequence_step_id),
                "execution_version": j.execution_version,
                "status": j.status,
                "scheduled_for": j.scheduled_for.isoformat(),
                "outbound_message_id": str(j.outbound_message_id)
                if j.outbound_message_id
                else None,
                "skip_or_cancel_reason": j.skip_or_cancel_reason,
            }
            for j in rows
        ]
    }


@router.post("/follow-ups/enroll", status_code=status.HTTP_201_CREATED, summary="Enroll a lead")
def enroll_lead(
    payload: EnrollRequest,
    session: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    e = FollowUpService(session, settings).enroll_lead(
        lead_id=payload.lead_id,
        sequence_id=payload.sequence_id,
    )
    return {"id": str(e.id), "status": e.status, "execution_version": e.execution_version}


@router.post("/follow-ups/{enrollment_id}/pause", summary="Pause an enrollment")
def pause_enrollment(
    enrollment_id: uuid.UUID,
    session: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    e = FollowUpService(session, settings).pause_enrollment(enrollment_id)
    return {"id": str(e.id), "status": e.status}


@router.post(
    "/follow-ups/{enrollment_id}/resume", summary="Resume an enrollment (rechecks consent)"
)
def resume_enrollment(
    enrollment_id: uuid.UUID,
    session: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    e = FollowUpService(session, settings).resume_enrollment(enrollment_id)
    return {"id": str(e.id), "status": e.status, "execution_version": e.execution_version}


@router.post("/follow-ups/{enrollment_id}/cancel", summary="Cancel an enrollment")
def cancel_enrollment(
    enrollment_id: uuid.UUID,
    payload: CancelRequest,
    session: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    e = FollowUpService(session, settings).cancel_enrollment(
        enrollment_id,
        reason=payload.reason,
    )
    return {"id": str(e.id), "status": e.status, "cancellation_reason": e.cancellation_reason}
