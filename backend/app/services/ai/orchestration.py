"""AI conversation orchestration service (replaces rule_engine as primary SMS path).

Design guarantees:
- NO database transaction is held open during slow LLM API calls.
- Optimistic version check (`WHERE version = :expected_version`) prevents stale
  workers from overwriting newer conversation state.
- Deterministic state machine (`state_machine.py`) and qualification rules
  (`qualification_service.py`) govern all state mutations — never raw LLM output.
- Deterministic reply outbox key (`sms.send_outbound:ai_reply:<inbound_msg_id>`)
  guarantees at most ONE committed reply intent per inbound message.
- Every LLM turn/fallback records an `ai_runs` observability entry without secrets.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.logging import correlation_id_ctx, get_logger
from app.integrations.llm.base import LLMProvider
from app.integrations.llm.exceptions import LLMError, LLMValidationError
from app.integrations.llm.schemas import CustomerIntent
from app.models import (
    AiRun,
    Conversation,
    ConversationState,
    HandoffPriority,
    Lead,
    LeadQualification,
    Message,
    MessageDeliveryStatus,
    MessageDirection,
    OutboxJob,
    OutboxJobStatus,
)
from app.services.ai.memory_service import build_bounded_context, merge_customer_attributes
from app.services.ai.qualification_service import evaluate_lead_qualification
from app.services.ai.safety_service import (
    SAFE_FALLBACK_MESSAGE,
    SUMMARY_SYSTEM_PROMPT,
    SYSTEM_PROMPT,
    detect_prompt_injection,
    sanitize_ai_response_text,
)
from app.services.ai.state_machine import compute_next_state
from app.services.ai.tools import execute_restricted_tool
from app.services.consent_service import is_opt_out_message
from app.utils.datetime_utils import utc_now
from app.utils.redaction import redact_text

logger = get_logger(__name__)

JOB_TYPE_SEND_OUTBOUND_SMS = "sms.send_outbound"
MAX_CONSECUTIVE_VALIDATION_FAILURES = 2


@dataclass(frozen=True)
class OrchestrationResult:
    skipped: bool
    skip_reason: str | None = None
    ai_run_id: uuid.UUID | None = None
    reply_message_id: uuid.UUID | None = None
    fallback_used: bool = False
    handoff_triggered: bool = False
    new_state: ConversationState | None = None
    stale_version_conflict: bool = False


class AiOrchestrationService:
    """Runs the bounded AI workflow safely across short DB transactions."""

    def __init__(
        self,
        *,
        session_factory: sessionmaker[Session],
        llm_provider: LLMProvider,
        settings: Settings,
        outbox_simulated: bool = True,
    ) -> None:
        self.session_factory = session_factory
        self.llm_provider = llm_provider
        self.settings = settings
        self.outbox_simulated = outbox_simulated

    def process_inbound_message(
        self,
        *,
        conversation_id: uuid.UUID,
        lead_id: uuid.UUID,
        inbound_message_id: uuid.UUID,
        source_event_id: uuid.UUID | None = None,
        opted_out_triggered: bool = False,
    ) -> OrchestrationResult:
        # --- Phase A: Short DB transaction — load bounded context & eligibility ---
        with self.session_factory() as session:
            conversation = session.get(Conversation, conversation_id)
            lead = session.get(Lead, lead_id)
            inbound = session.get(Message, inbound_message_id)
            if conversation is None or lead is None or inbound is None:
                return OrchestrationResult(skipped=True, skip_reason="missing_entity")

            # Stop automated replies while conversation is human-controlled.
            if conversation.human_controlled and not opted_out_triggered:
                return OrchestrationResult(skipped=True, skip_reason="human_controlled")

            # Opt-out enforcement: never allow AI to bypass opt-out.
            if lead.opted_out and not opted_out_triggered:
                return OrchestrationResult(skipped=True, skip_reason="lead_opted_out")

            # Idempotency guard: if this message already has a reply job, exit cleanly.
            reply_job_dedup = f"{JOB_TYPE_SEND_OUTBOUND_SMS}:ai_reply:{inbound.id}"
            existing_job = (
                session.query(OutboxJob.id)
                .filter(OutboxJob.deduplication_key == reply_job_dedup)
                .first()
            )
            if existing_job is not None:
                return OrchestrationResult(skipped=True, skip_reason="reply_already_queued")

            expected_version = conversation.version
            current_state = conversation.state
            existing_attrs = dict(conversation.customer_attributes or {})
            channel = conversation.channel.value
            consecutive_failures = conversation.consecutive_validation_failures
            context_snapshot, recent_messages = build_bounded_context(
                session,
                conversation=conversation,
                lead=lead,
                max_context_chars=self.settings.llm_max_context_tokens * 3,
            )
            latest_text = inbound.content
            opted_out_flag = lead.opted_out
            consent_flag = lead.outreach_consent

        # --- Phase B: External LLM call (NO DB transaction held open) ---
        injection_detected = detect_prompt_injection(latest_text)
        if injection_detected:
            logger.warning(
                "Potential prompt injection detected in customer message",
                extra={"conversation_id": str(conversation_id)},
            )

        fallback_used = False
        validation_failed = False
        error_summary: str | None = None
        retry_count = 0
        llm_result = None

        max_attempts = 1 + (1 if not self.llm_provider.is_simulated else 0)
        for attempt in range(max_attempts):
            try:
                llm_result = self.llm_provider.analyze_turn(
                    system_prompt=SYSTEM_PROMPT,
                    context_snapshot=context_snapshot,
                    recent_messages=recent_messages,
                    latest_user_message=latest_text,
                    channel=channel,
                )
                break
            except LLMValidationError as exc:
                validation_failed = True
                retry_count = attempt + 1
                error_summary = redact_text(exc.message)
                if attempt + 1 >= max_attempts:
                    fallback_used = True
            except LLMError as exc:
                retry_count = attempt + 1
                error_summary = redact_text(exc.message)
                if not exc.retryable or attempt + 1 >= max_attempts:
                    fallback_used = True
                    break

        # --- Phase C: Short DB transaction — deterministic state, version guard, persistence ---
        now = utc_now()
        with self.session_factory() as session:
            conversation = session.get(Conversation, conversation_id)
            lead = session.get(Lead, lead_id)
            if conversation is None or lead is None:
                return OrchestrationResult(skipped=True, skip_reason="missing_entity")

            # Check opt-out again immediately before persisting reply intent.
            if lead.opted_out and not opted_out_triggered and not is_opt_out_message(latest_text):
                return OrchestrationResult(skipped=True, skip_reason="lead_opted_out")

            if fallback_used or llm_result is None:
                new_failures = consecutive_failures + 1
                should_handoff = new_failures >= MAX_CONSECUTIVE_VALIDATION_FAILURES
                new_state = (
                    ConversationState.HANDOFF_REQUESTED
                    if should_handoff
                    else ConversationState.FAILED
                )
                updated_rows = session.execute(
                    update(Conversation)
                    .where(
                        Conversation.id == conversation_id,
                        Conversation.version == expected_version,
                    )
                    .values(
                        state=new_state,
                        version=expected_version + 1,
                        consecutive_validation_failures=new_failures,
                        last_processed_message_id=inbound_message_id,
                        human_controlled=True if should_handoff else conversation.human_controlled,
                        updated_at=now,
                    )
                ).rowcount
                if (updated_rows or 0) == 0:
                    session.rollback()
                    return OrchestrationResult(skipped=True, stale_version_conflict=True)

                if should_handoff:
                    execute_restricted_tool(
                        session,
                        tool_name="request_human_handoff",
                        arguments={
                            "reason": "repeated_ai_validation_or_provider_failure",
                            "priority": HandoffPriority.HIGH.value,
                            "summary_snapshot": conversation.summary_json,
                        },
                        authorized_conversation_id=conversation_id,
                        authorized_lead_id=lead_id,
                    )

                ai_run = AiRun(
                    conversation_id=conversation_id,
                    source_message_id=inbound_message_id,
                    request_id=correlation_id_ctx.get(),
                    provider=self.llm_provider.provider_name,
                    model=self.llm_provider.model_name,
                    operation="analyze_turn",
                    outcome="fallback",
                    is_simulated=self.llm_provider.is_simulated,
                    retry_count=retry_count,
                    validation_failed=validation_failed,
                    fallback_used=True,
                    handoff_triggered=should_handoff,
                    error_summary=error_summary,
                )
                session.add(ai_run)
                session.flush()

                reply_msg_id = self._enqueue_reply_once(
                    session,
                    conversation_id=conversation_id,
                    lead_id=lead_id,
                    inbound_message_id=inbound_message_id,
                    source_event_id=source_event_id,
                    reply_text=SAFE_FALLBACK_MESSAGE,
                    response_engine="safe_fallback_v1",
                    is_opt_out_confirmation=False,
                )
                session.commit()
                return OrchestrationResult(
                    skipped=False,
                    ai_run_id=ai_run.id,
                    reply_message_id=reply_msg_id,
                    fallback_used=True,
                    handoff_triggered=should_handoff,
                    new_state=new_state,
                )

            turn = llm_result.output
            extracted_dict = turn.customer_information.model_dump(exclude_none=True)
            if turn.insurance_category:
                extracted_dict["insurance_category"] = turn.insurance_category
            if turn.policy_requirement.value != "unknown":
                extracted_dict["policy_requirement"] = turn.policy_requirement.value
            if turn.timeframe:
                extracted_dict["timeframe"] = turn.timeframe
            if turn.callback_requested:
                extracted_dict["callback_requested"] = True
            if turn.callback_preference:
                extracted_dict["callback_preference"] = turn.callback_preference

            corrections = [(c.field_name, c.new_value) for c in turn.customer_corrections]
            merged_attrs = merge_customer_attributes(
                existing=existing_attrs,
                extracted=extracted_dict,
                corrections=corrections,
            )

            next_state = compute_next_state(
                current_state=current_state,
                turn_output=turn,
                merged_attributes=merged_attrs,
                opted_out=opted_out_flag,
            )
            handoff_triggered = (
                next_state == ConversationState.HANDOFF_REQUESTED
                or turn.human_handoff_required
                or turn.intent == CustomerIntent.COMPLAINT
            )

            # Evaluate deterministic lead qualification.
            qual = evaluate_lead_qualification(
                attributes=merged_attrs,
                opted_out=opted_out_flag,
                human_handoff_required=handoff_triggered,
                outreach_consent=consent_flag,
            )

            # Generate structured summary at milestones (qualification/callback/handoff).
            summary_payload = conversation.summary_json
            if next_state in (
                ConversationState.QUALIFICATION,
                ConversationState.CALLBACK_CONSENT,
                ConversationState.CALLBACK_PREFERENCE_COLLECTION,
                ConversationState.COMPLETED,
                ConversationState.HANDOFF_REQUESTED,
            ):
                summary_res = self.llm_provider.summarize_conversation(
                    system_prompt=SUMMARY_SYSTEM_PROMPT,
                    context_snapshot={
                        **context_snapshot,
                        "attributes": merged_attrs,
                        "qualification_status": qual.decision.value,
                    },
                    recent_messages=recent_messages,
                )
                summary_payload = summary_res.output.model_dump()

            updated_rows = session.execute(
                update(Conversation)
                .where(
                    Conversation.id == conversation_id,
                    Conversation.version == expected_version,
                )
                .values(
                    state=next_state,
                    version=expected_version + 1,
                    last_processed_message_id=inbound_message_id,
                    customer_attributes=merged_attrs,
                    pending_question=turn.suggested_next_action.value,
                    summary_json=summary_payload,
                    human_controlled=True if handoff_triggered else conversation.human_controlled,
                    consecutive_validation_failures=0,
                    updated_at=now,
                )
            ).rowcount
            if (updated_rows or 0) == 0:
                session.rollback()
                return OrchestrationResult(skipped=True, stale_version_conflict=True)

            # Execute allowed internal tools safely (idempotent & scoped).
            if merged_attrs.get("insurance_category"):
                execute_restricted_tool(
                    session,
                    tool_name="update_lead_attributes",
                    arguments={"insurance_category": str(merged_attrs["insurance_category"])},
                    authorized_conversation_id=conversation_id,
                    authorized_lead_id=lead_id,
                )

            if merged_attrs.get("callback_requested") and not opted_out_flag:
                notes = (
                    f"Preferred time: {merged_attrs['callback_preference']}"
                    if merged_attrs.get("callback_preference")
                    else "Callback requested via AI conversation."
                )
                execute_restricted_tool(
                    session,
                    tool_name="request_callback",
                    arguments={
                        "reason": "ai_callback_request",
                        "notes": notes,
                        "is_simulated": self.llm_provider.is_simulated or self.outbox_simulated,
                    },
                    authorized_conversation_id=conversation_id,
                    authorized_lead_id=lead_id,
                )

            if handoff_triggered:
                execute_restricted_tool(
                    session,
                    tool_name="request_human_handoff",
                    arguments={
                        "reason": turn.handoff_reason or turn.intent.value,
                        "priority": (
                            HandoffPriority.HIGH.value
                            if turn.intent == CustomerIntent.COMPLAINT
                            else HandoffPriority.NORMAL.value
                        ),
                        "summary_snapshot": summary_payload,
                    },
                    authorized_conversation_id=conversation_id,
                    authorized_lead_id=lead_id,
                )

            session.add(
                LeadQualification(
                    lead_id=lead_id,
                    conversation_id=conversation_id,
                    status=qual.decision,
                    priority_score=qual.priority_score,
                    reasons=qual.reasons,
                    evaluated_attributes=qual.evaluated_attributes,
                )
            )

            ai_run = AiRun(
                conversation_id=conversation_id,
                source_message_id=inbound_message_id,
                request_id=correlation_id_ctx.get(),
                provider=llm_result.provider,
                model=llm_result.model,
                operation="analyze_turn",
                outcome="completed",
                is_simulated=llm_result.is_simulated,
                latency_ms=llm_result.latency_ms,
                input_tokens=llm_result.usage.input_tokens,
                output_tokens=llm_result.usage.output_tokens,
                estimated_cost_usd=llm_result.usage.estimated_cost_usd,
                retry_count=retry_count,
                validation_failed=validation_failed,
                fallback_used=False,
                handoff_triggered=handoff_triggered,
                error_summary=error_summary,
            )
            session.add(ai_run)
            session.flush()

            safe_reply = sanitize_ai_response_text(turn.response_text)
            reply_msg_id = self._enqueue_reply_once(
                session,
                conversation_id=conversation_id,
                lead_id=lead_id,
                inbound_message_id=inbound_message_id,
                source_event_id=source_event_id,
                reply_text=safe_reply,
                response_engine=f"{llm_result.provider}:{llm_result.model}",
                is_opt_out_confirmation=opted_out_triggered,
            )
            session.commit()

            return OrchestrationResult(
                skipped=False,
                ai_run_id=ai_run.id,
                reply_message_id=reply_msg_id,
                fallback_used=False,
                handoff_triggered=handoff_triggered,
                new_state=next_state,
            )

    def _enqueue_reply_once(
        self,
        session: Session,
        *,
        conversation_id: uuid.UUID,
        lead_id: uuid.UUID,
        inbound_message_id: uuid.UUID,
        source_event_id: uuid.UUID | None,
        reply_text: str,
        response_engine: str,
        is_opt_out_confirmation: bool,
    ) -> uuid.UUID | None:
        reply_job_dedup = f"{JOB_TYPE_SEND_OUTBOUND_SMS}:ai_reply:{inbound_message_id}"
        existing = (
            session.query(OutboxJob.id)
            .filter(OutboxJob.deduplication_key == reply_job_dedup)
            .first()
        )
        if existing is not None:
            return None

        now = utc_now()
        reply_msg = Message(
            conversation_id=conversation_id,
            direction=MessageDirection.OUTBOUND,
            provider="mock" if self.outbox_simulated else "twilio",
            provider_message_id=None,
            content=reply_text,
            delivery_status=MessageDeliveryStatus.PENDING,
            is_simulated=self.outbox_simulated or self.llm_provider.is_simulated,
            response_engine=response_engine,
            created_at=now,
            updated_at=now,
        )
        session.add(reply_msg)
        session.flush()

        stmt = (
            pg_insert(OutboxJob)
            .values(
                source_event_id=source_event_id,
                job_type=JOB_TYPE_SEND_OUTBOUND_SMS,
                deduplication_key=reply_job_dedup,
                payload={
                    "lead_id": str(lead_id),
                    "conversation_id": str(conversation_id),
                    "message_id": str(reply_msg.id),
                    "reply_to_message_id": str(inbound_message_id),
                    "is_simulated": reply_msg.is_simulated,
                    "is_opt_out_confirmation": is_opt_out_confirmation,
                    "response_engine": response_engine,
                },
                status=OutboxJobStatus.PENDING,
                attempt_count=0,
                max_attempts=self.settings.worker_max_attempts,
                next_attempt_at=now,
                is_simulated=reply_msg.is_simulated,
            )
            .on_conflict_do_nothing(constraint="uq_outbox_jobs_deduplication_key")
        )
        session.execute(stmt)
        return reply_msg.id
