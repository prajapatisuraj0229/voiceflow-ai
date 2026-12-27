"""End-to-end Phase 4 demo CLI: Customer Inquiry → Qualified Lead → Mock CRM → Appointment.

Usage:
    python -m app.demo.run_phase4_demo

Runs strictly in DEMO MODE (no Twilio, OpenAI, HubSpot, or Google Calendar calls).
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.session import build_engine, build_session_factory
from app.integrations.crm.mock_provider import MockCRMProvider
from app.integrations.llm.mock_provider import MockLLMProvider
from app.integrations.telephony.mock_provider import MockTelephonyProvider
from app.models import (
    FollowUpSequence,
    FollowUpSequenceStep,
    InsuranceCategory,
    Lead,
    LeadStatus,
)
from app.services.ai.orchestration import AiOrchestrationService
from app.services.consent_service import record_opt_out
from app.services.crm.synchronization_service import CrmSynchronizationService
from app.services.follow_up_service import FollowUpService
from app.services.scheduling_service import SchedulingService
from app.services.telephony_service import TelephonyService
from app.utils.datetime_utils import utc_now


def main() -> None:
    settings = get_settings()
    if not settings.demo_mode:
        raise RuntimeError("Refusing to run demo CLI when DEMO_MODE=false.")
    configure_logging("WARNING")

    engine = build_engine(settings)
    session_factory = build_session_factory(engine)
    telephony = MockTelephonyProvider()
    llm = MockLLMProvider()
    crm = MockCRMProvider()

    print("=== VoiceFlow AI — Phase 4 End-to-End Demo (SIMULATED / DEMO MODE) ===")
    with session_factory() as session:
        lead = Lead(
            full_name="Taylor Morgan",
            phone_number="+14155550195",
            email="taylor.morgan@example.test",
            insurance_category=InsuranceCategory.OTHER,
            lead_status=LeadStatus.NEW,
            outreach_consent=True,
            consent_source="synthetic_demo",
            consent_recorded_at=utc_now(),
            timezone="America/New_York",
        )
        session.add(lead)
        session.commit()
        lead_id = lead.id
        print(f"1) Created synthetic lead: {lead_id}")

        tel = TelephonyService(session, telephony, settings)
        evt = telephony.parse_sms_event(
            {
                "MessageSid": "SM_PHASE4_DEMO_01",
                "From": lead.phone_number,
                "To": "+15005550006",
                "Body": "I need a new auto insurance policy within the next week.",
            }
        )
        ingest = tel.ingest_inbound_sms(evt, is_simulated=True, signature_valid=None)
        print(f"2) Ingested inbound SMS (duplicate={ingest.is_duplicate})")

    # Run AI orchestration
    with session_factory() as session:
        from app.models import Message

        msg = session.get(Message, ingest.message_id)
        conv_id = msg.conversation_id
    orch = AiOrchestrationService(
        session_factory=session_factory,
        llm_provider=llm,
        settings=settings,
    )
    res = orch.process_inbound_message(
        conversation_id=conv_id,
        lead_id=lead_id,
        inbound_message_id=ingest.message_id,
    )
    print(f"3) AI orchestrated turn → new_state={res.new_state.value}")

    with session_factory() as session:
        crm_svc = CrmSynchronizationService(session, crm)
        s1 = crm_svc.sync_lead(lead_id)
        s2 = crm_svc.sync_lead(lead_id)
        print(
            f"4) CRM sync: first={s1.action} ({s1.record.external_record_id}), second={s2.action}"
        )

        sched = SchedulingService(session, agency_timezone=settings.default_agency_timezone)
        target = date.today() + timedelta(days=2)
        slots = sched.list_available_slots(target_date=target, customer_timezone="America/New_York")
        appt = sched.book_appointment(
            lead_id=lead_id,
            start_at=slots[0].start_at_utc,
            customer_timezone="America/New_York",
        )
        print(f"5) Confirmed local appointment: {appt.id} at {appt.scheduled_at.isoformat()}")

        seq = FollowUpSequence(
            name=f"demo-seq-{datetime.now(UTC).timestamp():.0f}",
            trigger_condition="lead_qualified",
            enabled=True,
        )
        session.add(seq)
        session.flush()
        session.add(
            FollowUpSequenceStep(
                sequence_id=seq.id,
                step_order=1,
                delay_minutes=1440,
                channel="sms",
                message_template="Checking in on your auto insurance inquiry.",
            )
        )
        session.commit()
        fu = FollowUpService(session, settings)
        enrollment = fu.enroll_lead(lead_id=lead_id, sequence_id=seq.id)
        print(f"6) Follow-up enrolled: {enrollment.id} (status={enrollment.status})")

        lead = session.get(Lead, lead_id)
        record_opt_out(session, lead=lead, source="demo_stop")
        fu.cancel_enrollment(enrollment.id, reason="customer_opted_out")
        print("7) Opt-out recorded and follow-up enrollment canceled.")

    engine.dispose()
    print("=== Phase 4 Demo completed (simulated — no external API calls made) ===")


if __name__ == "__main__":
    main()
