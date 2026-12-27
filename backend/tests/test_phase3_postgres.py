"""PostgreSQL integration tests for Phase 3 AI orchestration, memory, handoff, and fallback."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.integrations.llm.mock_provider import MockLLMProvider
from app.models import (
    AiRun,
    CallbackRequest,
    Conversation,
    ConversationChannel,
    ConversationState,
    HumanHandoff,
    InsuranceCategory,
    Lead,
    Message,
    MessageDirection,
)
from app.services.ai.orchestration import AiOrchestrationService
from app.utils.datetime_utils import utc_now


def _seed_conv(
    session: Session, text: str, phone: str = "+14155550181"
) -> tuple[Lead, Conversation, Message]:
    lead = Lead(
        full_name="Phase 3 Lead",
        phone_number=phone,
        insurance_category=InsuranceCategory.OTHER,
        outreach_consent=True,
        consent_recorded_at=utc_now(),
    )
    session.add(lead)
    session.flush()
    conv = Conversation(lead_id=lead.id, channel=ConversationChannel.SMS)
    session.add(conv)
    session.flush()
    msg = Message(
        conversation_id=conv.id,
        direction=MessageDirection.INBOUND,
        provider="mock",
        provider_message_id=f"SM_{msg_uid()}" if (msg_uid := lambda: str(conv.id)[:8]) else "x",
        content=text,
        is_simulated=True,
    )
    session.add(msg)
    session.commit()
    return lead, conv, msg


def test_ai_orchestration_persists_memory_qualification_and_summary(
    pg_engine: Engine,
    db_session: Session,
    test_settings: Settings,
) -> None:
    session_factory = sessionmaker(bind=pg_engine, autoflush=False, expire_on_commit=False)
    lead, conv, msg1 = _seed_conv(
        db_session, "I need a new auto insurance policy within the next week."
    )

    orch = AiOrchestrationService(
        session_factory=session_factory,
        llm_provider=MockLLMProvider(),
        settings=test_settings,
    )
    res1 = orch.process_inbound_message(
        conversation_id=conv.id,
        lead_id=lead.id,
        inbound_message_id=msg1.id,
    )
    assert res1.skipped is False
    assert res1.new_state == ConversationState.CALLBACK_CONSENT

    # Re-processing the same message must NOT create a duplicate reply.
    dup = orch.process_inbound_message(
        conversation_id=conv.id,
        lead_id=lead.id,
        inbound_message_id=msg1.id,
    )
    assert dup.skipped is True
    assert dup.skip_reason == "reply_already_queued"

    # Follow-up turn requesting callback with time preference.
    with session_factory() as s:
        msg2 = Message(
            conversation_id=conv.id,
            direction=MessageDirection.INBOUND,
            provider="mock",
            provider_message_id="SM_FOLLOWUP_2",
            content="Yes please, tomorrow morning works.",
            is_simulated=True,
        )
        s.add(msg2)
        s.commit()
        msg2_id = msg2.id

    res2 = orch.process_inbound_message(
        conversation_id=conv.id,
        lead_id=lead.id,
        inbound_message_id=msg2_id,
    )
    assert res2.new_state == ConversationState.COMPLETED
    with session_factory() as check:
        assert check.execute(select(func.count(CallbackRequest.id))).scalar_one() == 1
        assert check.execute(select(func.count(AiRun.id))).scalar_one() == 2
        updated_conv = check.get(Conversation, conv.id)
        assert updated_conv.summary_json is not None


def test_ai_timeout_uses_safe_fallback_and_human_handoff_stops_replies(
    pg_engine: Engine,
    db_session: Session,
    test_settings: Settings,
) -> None:
    session_factory = sessionmaker(bind=pg_engine, autoflush=False, expire_on_commit=False)
    lead, conv, msg1 = _seed_conv(db_session, "I want a personalized quote.", phone="+14155550182")

    llm = MockLLMProvider()
    llm.set_failure_mode("timeout")
    orch = AiOrchestrationService(
        session_factory=session_factory,
        llm_provider=llm,
        settings=test_settings,
    )
    res = orch.process_inbound_message(
        conversation_id=conv.id,
        lead_id=lead.id,
        inbound_message_id=msg1.id,
    )
    assert res.fallback_used is True

    # Reset and trigger human handoff explicitly.
    llm.set_failure_mode(None)
    with session_factory() as s:
        msg2 = Message(
            conversation_id=conv.id,
            direction=MessageDirection.INBOUND,
            provider="mock",
            provider_message_id="SM_HANDOFF_2",
            content="Please let me speak to a human agent.",
            is_simulated=True,
        )
        s.add(msg2)
        s.commit()
        msg2_id = msg2.id

    res_handoff = orch.process_inbound_message(
        conversation_id=conv.id,
        lead_id=lead.id,
        inbound_message_id=msg2_id,
    )
    assert res_handoff.handoff_triggered is True
    with session_factory() as check:
        assert check.execute(select(func.count(HumanHandoff.id))).scalar_one() == 1
        assert check.get(Conversation, conv.id).human_controlled is True
