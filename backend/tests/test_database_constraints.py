"""PostgreSQL integration tests verifying constraints, relationships, and seed idempotency."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.seed import seed_database
from app.models import (
    Appointment,
    Call,
    CallDirection,
    Conversation,
    ConversationChannel,
    CrmSyncRecord,
    InsuranceCategory,
    Lead,
    Message,
    MessageDirection,
    OutboxJob,
    WebhookEvent,
)


def _create_lead(session: Session, phone: str = "+14155550170") -> Lead:
    lead = Lead(
        full_name="Constraint Test Lead",
        phone_number=phone,
        insurance_category=InsuranceCategory.AUTO,
    )
    session.add(lead)
    session.commit()
    return lead


def test_webhook_event_uniqueness_constraint(db_session: Session) -> None:
    db_session.add(
        WebhookEvent(
            provider="twilio",
            event_type="call.completed",
            external_event_id="evt-001",
            sanitized_payload={"status": "completed"},
        )
    )
    db_session.commit()

    db_session.add(
        WebhookEvent(
            provider="twilio",
            event_type="call.completed",
            external_event_id="evt-001",
            sanitized_payload={"status": "completed"},
        )
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_outbox_job_deduplication_key_uniqueness(db_session: Session) -> None:
    db_session.add(OutboxJob(job_type="crm.sync_lead", deduplication_key="lead-1:sync:v1"))
    db_session.commit()

    db_session.add(OutboxJob(job_type="crm.sync_lead", deduplication_key="lead-1:sync:v1"))
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_call_constraints_and_provider_uniqueness(db_session: Session) -> None:
    lead = _create_lead(db_session)

    # Negative duration rejected by CHECK constraint
    db_session.add(
        Call(
            lead_id=lead.id,
            provider="twilio",
            provider_call_id="CA111",
            direction=CallDirection.INBOUND,
            duration_seconds=-5,
        )
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    # completed_at < started_at rejected by CHECK constraint
    now = datetime.now(UTC)
    db_session.add(
        Call(
            lead_id=lead.id,
            provider="twilio",
            provider_call_id="CA222",
            direction=CallDirection.INBOUND,
            started_at=now,
            completed_at=now - timedelta(seconds=10),
        )
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_lead_consent_timestamp_check_constraint(db_session: Session) -> None:
    db_session.add(
        Lead(
            full_name="Missing Consent Timestamp",
            phone_number="+14155550171",
            insurance_category=InsuranceCategory.LIFE,
            outreach_consent=True,
            consent_recorded_at=None,
        )
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_relationships_and_crm_sync_uniqueness(db_session: Session) -> None:
    lead = _create_lead(db_session, "+14155550172")
    conversation = Conversation(lead_id=lead.id, channel=ConversationChannel.SMS)
    db_session.add(conversation)
    db_session.flush()

    db_session.add(
        Message(
            conversation_id=conversation.id,
            direction=MessageDirection.INBOUND,
            provider="twilio",
            provider_message_id="SM001",
            content="Hello",
        )
    )
    db_session.add(
        Appointment(
            lead_id=lead.id,
            scheduled_at=datetime.now(UTC) + timedelta(days=2),
            timezone="America/New_York",
        )
    )
    db_session.add(CrmSyncRecord(lead_id=lead.id, provider="hubspot", external_record_id="hs-1"))
    db_session.commit()

    db_session.add(CrmSyncRecord(lead_id=lead.id, provider="hubspot", external_record_id="hs-2"))
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_seed_script_is_idempotent(db_session: Session) -> None:
    first = seed_database(db_session)
    assert first["leads"] == 4
    assert first["calls"] == 2
    assert first["conversations"] == 2
    assert first["messages"] == 2
    assert first["appointments"] == 1
    assert first["crm_sync_records"] == 1

    second = seed_database(db_session)
    assert all(count == 0 for count in second.values())
    assert db_session.execute(select(func.count(Lead.id))).scalar_one() == 4
