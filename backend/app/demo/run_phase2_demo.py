"""Runnable CLI demonstrating the Phase 2 workflow in DEMO MODE (no paid credentials).

Scenario: Duplicate SMS Webhook Prevention + Inbound IVR Menu
Usage:
    python -m app.demo.run_phase2_demo
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.session import build_engine, build_session_factory
from app.integrations.telephony.mock_provider import MockTelephonyProvider
from app.models import (
    Message,
    MessageDirection,
    OutboxJob,
    WebhookEvent,
)
from app.services.ivr_service import IvrService
from app.services.telephony_service import TelephonyService
from app.workers.outbox_worker import OutboxWorker


def main() -> None:
    settings = get_settings()
    if not settings.demo_mode:
        raise RuntimeError("Refusing to run demo CLI when DEMO_MODE=false.")
    configure_logging("WARNING")

    engine = build_engine(settings)
    session_factory = build_session_factory(engine)
    provider = MockTelephonyProvider()

    message_sid = "SMDEMO_DUPLICATE_TEST_0001"
    from_number = "+14155550199"

    def submit_once(_idx: int) -> bool:
        with session_factory() as session:
            svc = TelephonyService(session, provider, settings)
            event = provider.parse_sms_event(
                {
                    "MessageSid": message_sid,
                    "From": from_number,
                    "To": "+15005550006",
                    "Body": "I need car insurance.",
                }
            )
            res = svc.ingest_inbound_sms(event, is_simulated=True, signature_valid=None)
            return res.is_duplicate

    print("=== VoiceFlow AI — Phase 2 Demo (DEMO MODE, Simulated Provider) ===")
    print("1) Submitting 10 concurrent inbound SMS webhooks with MessageSid:", message_sid)
    with ThreadPoolExecutor(max_workers=10) as pool:
        results = list(pool.map(submit_once, range(10)))
    print(f"   Accepted unique: {results.count(False)} | Duplicates ignored: {results.count(True)}")

    print("2) Draining durable PostgreSQL outbox worker...")
    worker = OutboxWorker(session_factory=session_factory, provider=provider, settings=settings)
    processed = worker.drain(max_jobs=20)
    print(f"   Jobs processed: {processed}")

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

        print("3) Verifying database state:")
        print(f"   Inbound messages created for MessageSid: {inbound_count}")
        print(f"   Processing jobs created for MessageSid:  {job_count}")
        print(f"   Total outbound reply intents created:    {outbound_count}")
        print(f"   Duplicate observations recorded:         {evt.duplicate_count}")

        print("4) Simulating inbound IVR call + DTMF option 0 (callback request)...")
        ivr = IvrService(session, provider)
        call_evt = provider.parse_voice_event(
            {
                "CallSid": "CADEMO_IVR_0001",
                "From": from_number,
                "To": "+15005550006",
                "CallStatus": "ringing",
            }
        )
        greeting = ivr.handle_inbound_call(
            call_evt,
            menu_action_url="http://localhost:8000/api/v1/webhooks/twilio/voice/menu",
            is_simulated=True,
        )
        print("   Greeting TwiML generated (length):", len(greeting.twiml_xml))
        menu_evt = provider.parse_voice_event(
            {
                "CallSid": "CADEMO_IVR_0001",
                "From": from_number,
                "To": "+15005550006",
                "Digits": "0",
            }
        )
        cb_outcome = ivr.handle_menu_selection(
            menu_evt,
            menu_action_url="http://localhost:8000/api/v1/webhooks/twilio/voice/menu",
            attempt=1,
            is_simulated=True,
        )
        print("   IVR menu outcome:", cb_outcome.selected_action)

    engine.dispose()
    print("=== Demo completed (simulated — no real calls or SMS sent) ===")


if __name__ == "__main__":
    main()
