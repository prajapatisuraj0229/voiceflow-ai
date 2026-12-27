"""PostgreSQL integration tests for Phase 4 CRM sync, scheduling, follow-ups, and timeline."""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import AppError, ConflictError
from app.integrations.crm.mock_provider import MockCRMProvider
from app.models import (
    AppointmentStatus,
    FollowUpJob,
    FollowUpSequence,
    FollowUpSequenceStep,
    InsuranceCategory,
    Lead,
    LeadActivityEvent,
)
from app.services.crm.synchronization_service import CrmSynchronizationService
from app.services.follow_up_service import FollowUpService
from app.services.scheduling_service import SchedulingService
from app.utils.datetime_utils import utc_now


def _create_lead(
    session: Session,
    phone: str = "+14155550190",
    *,
    consent: bool = True,
) -> Lead:
    lead = Lead(
        full_name="Phase 4 Customer",
        phone_number=phone,
        email="p4@example.test",
        insurance_category=InsuranceCategory.AUTO,
        outreach_consent=consent,
        consent_recorded_at=utc_now() if consent else None,
        timezone="America/New_York",
    )
    session.add(lead)
    session.commit()
    return lead


def test_crm_sync_skips_unchanged_and_handles_ambiguous(db_session: Session) -> None:
    lead = _create_lead(db_session)
    crm = MockCRMProvider()
    svc = CrmSynchronizationService(db_session, crm)

    first = svc.sync_lead(lead.id)
    assert first.action == "created"
    assert first.record.external_record_id is not None

    second = svc.sync_lead(lead.id)
    assert second.action == "skipped_unchanged"

    crm.set_failure_mode("ambiguous")
    third = svc.sync_lead(lead.id, force=True)
    assert third.action == "conflict"


def test_scheduling_prevents_double_booking_and_supports_cancel(db_session: Session) -> None:
    lead = _create_lead(db_session, "+14155550191")
    sched = SchedulingService(db_session, agency_timezone="America/New_York")
    target_date = date(2027, 1, 15)
    slots = sched.list_available_slots(target_date=target_date, customer_timezone="America/Chicago")
    assert len(slots) > 0

    slot_start = slots[0].start_at_utc
    appt = sched.book_appointment(
        lead_id=lead.id,
        start_at=slot_start,
        customer_timezone="America/Chicago",
    )
    assert appt.status == AppointmentStatus.CONFIRMED

    with pytest.raises(ConflictError):
        sched.book_appointment(
            lead_id=lead.id,
            start_at=slot_start,
            customer_timezone="America/Chicago",
        )

    canceled = sched.cancel_appointment(appt.id, reason="customer_requested")
    assert canceled.status == AppointmentStatus.CANCELED
    assert (
        db_session.execute(
            select(func.count(LeadActivityEvent.id)).where(LeadActivityEvent.lead_id == lead.id)
        ).scalar_one()
        >= 2
    )


def test_follow_up_enrollment_dedup_and_opt_out_suppression(
    db_session: Session,
    test_settings: Settings,
) -> None:
    lead = _create_lead(db_session, "+14155550192", consent=True)
    no_consent = _create_lead(db_session, "+14155550193", consent=False)

    seq = FollowUpSequence(
        name="auto-demo-seq",
        trigger_condition="lead_qualified",
        enabled=True,
    )
    db_session.add(seq)
    db_session.flush()
    db_session.add(
        FollowUpSequenceStep(
            sequence_id=seq.id,
            step_order=1,
            delay_minutes=1440,
            channel="sms",
            message_template="Reminder",
        )
    )
    db_session.commit()

    fu = FollowUpService(db_session, test_settings)
    with pytest.raises(AppError):
        fu.enroll_lead(lead_id=no_consent.id, sequence_id=seq.id)

    e1 = fu.enroll_lead(lead_id=lead.id, sequence_id=seq.id)
    e2 = fu.enroll_lead(lead_id=lead.id, sequence_id=seq.id)
    assert e1.id == e2.id
    assert db_session.execute(select(func.count(FollowUpJob.id))).scalar_one() == 1

    # Opt-out prevents resume
    lead.opted_out = True
    lead.opted_out_at = datetime.now(UTC)
    db_session.commit()
    with pytest.raises(AppError):
        fu.resume_enrollment(e1.id)
