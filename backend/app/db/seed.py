"""Idempotent synthetic seed script using strictly fictional demo records.

Usage:
    python -m app.db.seed
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import configure_logging, get_logger
from app.db.session import build_engine, build_session_factory
from app.models import (
    Appointment,
    AppointmentStatus,
    Call,
    CallDirection,
    CallStatus,
    Conversation,
    ConversationChannel,
    ConversationStatus,
    CrmSyncRecord,
    CrmSyncStatus,
    InsuranceCategory,
    Lead,
    LeadStatus,
    Message,
    MessageDeliveryStatus,
    MessageDirection,
    QualificationStatus,
)

logger = get_logger(__name__)

# Fictional 555-01xx numbers (reserved for fictitious use in North America).
SYNTHETIC_LEADS = [
    {
        "full_name": "Jordan Patel",
        "phone_number": "+14155550101",
        "email": "jordan.patel@example.test",
        "insurance_category": InsuranceCategory.AUTO,
        "lead_status": LeadStatus.QUALIFIED,
        "qualification_status": QualificationStatus.QUALIFIED,
        "outreach_consent": True,
        "opted_out": False,
        "consent_source": "synthetic_web_form",
        "timezone": "America/Los_Angeles",
    },
    {
        "full_name": "Maya Thompson",
        "phone_number": "+13125550102",
        "email": "maya.thompson@example.test",
        "insurance_category": InsuranceCategory.HOME,
        "lead_status": LeadStatus.APPOINTMENT_SCHEDULED,
        "qualification_status": QualificationStatus.QUALIFIED,
        "outreach_consent": True,
        "opted_out": False,
        "consent_source": "synthetic_inbound_ivr",
        "timezone": "America/Chicago",
    },
    {
        "full_name": "Devon Brooks",
        "phone_number": "+12125550103",
        "email": "devon.brooks@example.test",
        "insurance_category": InsuranceCategory.LIFE,
        "lead_status": LeadStatus.NEW,
        "qualification_status": QualificationStatus.PENDING,
        "outreach_consent": False,
        "opted_out": False,
        "consent_source": None,
        "timezone": "America/New_York",
    },
    {
        "full_name": "Elena Garcia",
        "phone_number": "+15125550104",
        "email": None,
        "insurance_category": InsuranceCategory.COMMERCIAL,
        "lead_status": LeadStatus.ARCHIVED,
        "qualification_status": QualificationStatus.DISQUALIFIED,
        "outreach_consent": True,
        "opted_out": True,
        "consent_source": "synthetic_quote_request",
        "timezone": "America/Chicago",
    },
]


def seed_database(session: Session) -> dict[str, int]:
    """Insert fictional demo data idempotently and return count of created rows."""
    now = datetime.now(UTC)
    created = {
        "leads": 0,
        "conversations": 0,
        "messages": 0,
        "calls": 0,
        "appointments": 0,
        "crm_sync_records": 0,
    }

    leads_by_phone: dict[str, Lead] = {}
    for spec in SYNTHETIC_LEADS:
        existing = session.execute(
            select(Lead).where(Lead.phone_number == spec["phone_number"])
        ).scalar_one_or_none()
        if existing is not None:
            leads_by_phone[existing.phone_number] = existing
            continue

        lead = Lead(
            full_name=spec["full_name"],
            phone_number=spec["phone_number"],
            email=spec["email"],
            insurance_category=spec["insurance_category"],
            lead_status=spec["lead_status"],
            qualification_status=spec["qualification_status"],
            outreach_consent=spec["outreach_consent"],
            opted_out=spec["opted_out"],
            consent_source=spec["consent_source"],
            consent_recorded_at=(now - timedelta(days=5)) if spec["outreach_consent"] else None,
            opted_out_at=(now - timedelta(days=1)) if spec["opted_out"] else None,
            timezone=spec["timezone"],
        )
        session.add(lead)
        session.flush()
        leads_by_phone[lead.phone_number] = lead
        created["leads"] += 1

    jordan = leads_by_phone["+14155550101"]
    maya = leads_by_phone["+13125550102"]

    # Seed one SMS conversation + messages for Jordan
    jordan_conv = session.execute(
        select(Conversation).where(
            Conversation.lead_id == jordan.id,
            Conversation.channel == ConversationChannel.SMS,
        )
    ).scalar_one_or_none()
    if jordan_conv is None:
        jordan_conv = Conversation(
            lead_id=jordan.id,
            channel=ConversationChannel.SMS,
            status=ConversationStatus.ACTIVE,
        )
        session.add(jordan_conv)
        session.flush()
        created["conversations"] += 1

        sample_messages = [
            (
                MessageDirection.INBOUND,
                "synthetic-seed-msg-001",
                "Hi, looking to compare auto insurance quotes for two vehicles.",
                MessageDeliveryStatus.RECEIVED,
            ),
            (
                MessageDirection.OUTBOUND,
                "synthetic-seed-msg-002",
                "Thanks Jordan — an independent agent can review options with you shortly.",
                MessageDeliveryStatus.DELIVERED,
            ),
        ]
        for direction, provider_msg_id, content, delivery_status in sample_messages:
            session.add(
                Message(
                    conversation_id=jordan_conv.id,
                    direction=direction,
                    provider="synthetic_demo",
                    provider_message_id=provider_msg_id,
                    content=content,
                    delivery_status=delivery_status,
                )
            )
            created["messages"] += 1

    # Seed calls with stable synthetic provider IDs for idempotency
    call_specs = [
        (
            jordan.id,
            "synthetic-seed-call-001",
            CallDirection.INBOUND,
            CallStatus.COMPLETED,
            185,
            now - timedelta(days=2, hours=1),
            now - timedelta(days=2, hours=1) + timedelta(seconds=185),
        ),
        (
            maya.id,
            "synthetic-seed-call-002",
            CallDirection.OUTBOUND,
            CallStatus.COMPLETED,
            242,
            now - timedelta(days=1, hours=3),
            now - timedelta(days=1, hours=3) + timedelta(seconds=242),
        ),
    ]
    for lead_id, provider_call_id, direction, status, duration, started, completed in call_specs:
        existing_call = session.execute(
            select(Call).where(
                Call.provider == "synthetic_demo",
                Call.provider_call_id == provider_call_id,
            )
        ).scalar_one_or_none()
        if existing_call is None:
            session.add(
                Call(
                    lead_id=lead_id,
                    provider="synthetic_demo",
                    provider_call_id=provider_call_id,
                    direction=direction,
                    status=status,
                    duration_seconds=duration,
                    started_at=started,
                    completed_at=completed,
                )
            )
            created["calls"] += 1

    # Seed one voice conversation for Maya
    maya_conv = session.execute(
        select(Conversation).where(
            Conversation.lead_id == maya.id,
            Conversation.channel == ConversationChannel.VOICE,
        )
    ).scalar_one_or_none()
    if maya_conv is None:
        session.add(
            Conversation(
                lead_id=maya.id,
                channel=ConversationChannel.VOICE,
                status=ConversationStatus.CLOSED,
            )
        )
        created["conversations"] += 1

    # Seed one appointment request for Maya
    existing_appt = session.execute(
        select(Appointment).where(Appointment.lead_id == maya.id)
    ).scalar_one_or_none()
    if existing_appt is None:
        session.add(
            Appointment(
                lead_id=maya.id,
                scheduled_at=now + timedelta(days=3),
                timezone=maya.timezone,
                status=AppointmentStatus.CONFIRMED,
                notes="Synthetic consultation request for homeowners policy review.",
            )
        )
        created["appointments"] += 1

    # Seed one pending CRM sync placeholder record for Jordan
    existing_crm = session.execute(
        select(CrmSyncRecord).where(
            CrmSyncRecord.lead_id == jordan.id,
            CrmSyncRecord.provider == "synthetic_crm",
        )
    ).scalar_one_or_none()
    if existing_crm is None:
        session.add(
            CrmSyncRecord(
                lead_id=jordan.id,
                provider="synthetic_crm",
                external_record_id=None,
                sync_status=CrmSyncStatus.PENDING,
            )
        )
        created["crm_sync_records"] += 1

    session.commit()
    return created


def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    engine = build_engine(settings)
    session_factory = build_session_factory(engine)
    try:
        with session_factory() as session:
            summary = seed_database(session)
        logger.info("Synthetic seed completed", extra={"created_counts": summary})
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
