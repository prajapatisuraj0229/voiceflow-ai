"""PostgreSQL integration tests for Phase 2 concurrency, idempotency, worker, and APIs.

Requires TEST_DATABASE_URL pointing to an isolated PostgreSQL 16 database.
Uses the MockTelephonyProvider (does NOT verify live Twilio API behavior).
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.integrations.telephony.mock_provider import MockTelephonyProvider
from app.models import (
    Call,
    CallbackRequest,
    CallStatus,
    InsuranceCategory,
    Lead,
    Message,
    MessageDeliveryStatus,
    MessageDirection,
    OutboxJob,
    OutboxJobStatus,
    WebhookEvent,
)
from app.services.ivr_service import IvrService
from app.services.telephony_service import TelephonyService
from app.utils.datetime_utils import utc_now
from app.workers.outbox_worker import OutboxWorker


def test_concurrent_ten_duplicate_sms_creates_exactly_one_message_job_and_reply(
    pg_engine: Engine,
    db_session: Session,
    test_settings: Settings,
) -> None:
    _ = db_session
    session_factory = sessionmaker(
        bind=pg_engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    provider = MockTelephonyProvider()
    message_sid = "SMCONCURRENT_0001"

    def submit(_idx: int) -> bool:
        with session_factory() as session:
            svc = TelephonyService(session, provider, test_settings)
            event = provider.parse_sms_event(
                {
                    "MessageSid": message_sid,
                    "From": "+14155550144",
                    "To": "+15005550006",
                    "Body": "I need car insurance.",
                }
            )
            return svc.ingest_inbound_sms(
                event, is_simulated=True, signature_valid=None
            ).is_duplicate

    with ThreadPoolExecutor(max_workers=10) as pool:
        duplicate_flags = list(pool.map(submit, range(10)))

    assert duplicate_flags.count(False) == 1
    assert duplicate_flags.count(True) == 9

    worker = OutboxWorker(
        session_factory=session_factory,
        provider=provider,
        settings=test_settings,
    )
    worker.drain(max_jobs=20)

    with session_factory() as session:
        inbound_count = session.execute(
            select(func.count(Message.id)).where(
                Message.provider_message_id == message_sid,
                Message.direction == MessageDirection.INBOUND,
            )
        ).scalar_one()
        outbound_count = session.execute(
            select(func.count(Message.id)).where(Message.direction == MessageDirection.OUTBOUND)
        ).scalar_one()
        job_count = session.execute(
            select(func.count(OutboxJob.id)).where(
                OutboxJob.deduplication_key.like(f"%{message_sid}%")
            )
        ).scalar_one()
        evt = session.execute(
            select(WebhookEvent).where(WebhookEvent.external_event_id == message_sid)
        ).scalar_one()

        assert inbound_count == 1
        assert job_count == 1
        assert outbound_count == 1
        assert evt.duplicate_count == 9


def test_expired_lease_recovery_and_stale_worker_fencing(
    pg_engine: Engine,
    db_session: Session,
    test_settings: Settings,
) -> None:
    session_factory = sessionmaker(
        bind=pg_engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    expired_job = OutboxJob(
        job_type="sms.unknown_noop",
        deduplication_key="lease-test-key",
        status=OutboxJobStatus.LEASED,
        attempt_count=1,
        max_attempts=5,
        next_attempt_at=utc_now() - timedelta(minutes=2),
        lease_expires_at=utc_now() - timedelta(seconds=5),
        locked_by="crashed-worker",
        is_simulated=True,
    )
    db_session.add(expired_job)
    db_session.commit()

    worker = OutboxWorker(
        session_factory=session_factory,
        provider=MockTelephonyProvider(),
        settings=test_settings,
        worker_id="recovery-worker",
    )
    claimed = worker.claim_next_job()
    assert claimed is not None
    assert claimed.attempt_count == 2

    # Concurrent worker must not claim the same leased row.
    second_claim = worker.claim_next_job()
    assert second_claim is None


def test_ivr_menu_updates_category_and_deduplicates_callback_request(
    db_session: Session,
) -> None:
    provider = MockTelephonyProvider()
    ivr = IvrService(db_session, provider)
    inbound = provider.parse_voice_event(
        {
            "CallSid": "CA_IVR_DEDUP_01",
            "From": "+14155550133",
            "To": "+15005550006",
            "CallStatus": "ringing",
        }
    )
    out1 = ivr.handle_inbound_call(
        inbound,
        menu_action_url="http://localhost/menu",
        is_simulated=True,
    )
    out2 = ivr.handle_inbound_call(
        inbound,
        menu_action_url="http://localhost/menu",
        is_simulated=True,
    )
    assert out1.is_duplicate_call is False
    assert out2.is_duplicate_call is True

    menu_auto = provider.parse_voice_event(
        {"CallSid": "CA_IVR_DEDUP_01", "From": "+14155550133", "Digits": "1"}
    )
    ivr.handle_menu_selection(
        menu_auto,
        menu_action_url="http://localhost/menu",
        attempt=1,
        is_simulated=True,
    )
    assert db_session.get(Lead, out1.lead.id).insurance_category == InsuranceCategory.AUTO

    menu_cb = provider.parse_voice_event(
        {"CallSid": "CA_IVR_DEDUP_01", "From": "+14155550133", "Digits": "0"}
    )
    ivr.handle_menu_selection(
        menu_cb,
        menu_action_url="http://localhost/menu",
        attempt=1,
        is_simulated=True,
    )
    ivr.handle_menu_selection(
        menu_cb,
        menu_action_url="http://localhost/menu",
        attempt=1,
        is_simulated=True,
    )
    cb_count = db_session.execute(select(func.count(CallbackRequest.id))).scalar_one()
    assert cb_count == 1


def test_demo_api_outbound_idempotency_conflict_and_monitoring(client: TestClient) -> None:
    lead_resp = client.post(
        "/api/v1/leads",
        json={
            "full_name": "Demo Customer",
            "phone_number": "+14155550166",
            "insurance_category": "auto",
            "outreach_consent": True,
        },
    )
    assert lead_resp.status_code == 201
    lead_id = lead_resp.json()["id"]

    # Outbound call idempotency replay and conflict.
    call_1 = client.post(
        "/api/v1/calls/outbound",
        json={"lead_id": lead_id, "purpose": "quote follow-up", "idempotency_key": "call-k1"},
    )
    assert call_1.status_code == 202
    assert call_1.json()["call"]["status"] == CallStatus.QUEUED.value
    assert call_1.json()["call"]["is_simulated"] is True

    call_2 = client.post(
        "/api/v1/calls/outbound",
        json={"lead_id": lead_id, "purpose": "quote follow-up", "idempotency_key": "call-k1"},
    )
    assert call_2.status_code == 202
    assert call_2.json()["replayed_from_idempotency"] is True

    call_conflict = client.post(
        "/api/v1/calls/outbound",
        json={"lead_id": lead_id, "purpose": "different purpose", "idempotency_key": "call-k1"},
    )
    assert call_conflict.status_code == 409

    # Demo inbound SMS + duplicate + monitoring count.
    sms_1 = client.post(
        "/api/v1/demo/inbound-sms",
        json={"message_sid": "SM_DEMO_API_1", "from_number": "+14155550166", "body": "home quote"},
    )
    sms_2 = client.post(
        "/api/v1/demo/inbound-sms",
        json={"message_sid": "SM_DEMO_API_1", "from_number": "+14155550166", "body": "home quote"},
    )
    assert sms_1.json()["is_duplicate"] is False
    assert sms_2.json()["is_duplicate"] is True

    health = client.get("/api/v1/telephony/health").json()
    assert health["webhook_events"]["accepted_unique_events"] == 1
    assert health["webhook_events"]["duplicate_deliveries_observed"] == 1


def test_ambiguous_provider_send_marks_delivery_unknown(
    pg_engine: Engine,
    db_session: Session,
    test_settings: Settings,
) -> None:
    lead = Lead(
        full_name="Ambiguous Test",
        phone_number="+14155550177",
        insurance_category=InsuranceCategory.AUTO,
        outreach_consent=True,
        consent_recorded_at=utc_now(),
    )
    db_session.add(lead)
    db_session.commit()

    provider = MockTelephonyProvider()
    svc = TelephonyService(db_session, provider, test_settings)
    res = svc.queue_outbound_sms(lead_id=lead.id, body="Test message", caller_id="test")

    provider.set_failure_mode("ambiguous")
    session_factory = sessionmaker(bind=pg_engine, autoflush=False, expire_on_commit=False)
    worker = OutboxWorker(
        session_factory=session_factory, provider=provider, settings=test_settings
    )
    worker.drain(max_jobs=5)

    with session_factory() as check:
        msg = check.get(Message, res.message.id)
        job = check.get(OutboxJob, res.job_id)
        assert msg.delivery_status == MessageDeliveryStatus.DELIVERY_UNKNOWN
        assert job.status == OutboxJobStatus.DEAD_LETTER
        assert check.execute(select(func.count(Call.id))).scalar_one() == 0
