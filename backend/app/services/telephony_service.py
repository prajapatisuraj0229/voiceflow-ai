"""Core telephony service for inbound/outbound SMS, outbound calls, and status callbacks."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import NotFoundError
from app.core.logging import get_logger
from app.integrations.telephony.base import TelephonyProvider
from app.integrations.telephony.exceptions import (
    AmbiguousProviderOutcomeError,
    PermanentProviderError,
    RetryableProviderError,
)
from app.integrations.telephony.schemas import (
    OutboundCallRequest,
    OutboundSmsRequest,
    ParsedSmsEvent,
    ParsedVoiceEvent,
)
from app.models import (
    Call,
    CallDirection,
    CallStatus,
    Conversation,
    ConversationChannel,
    ConversationStatus,
    InsuranceCategory,
    Lead,
    LeadStatus,
    Message,
    MessageDeliveryStatus,
    MessageDirection,
    OutboxJob,
    OutboxJobStatus,
    ProviderStatusEvent,
    WebhookEvent,
    WebhookProcessingStatus,
)
from app.services.consent_service import authorize_outreach, is_opt_out_message, record_opt_out
from app.services.idempotency_service import (
    compute_request_hash,
    lookup_idempotency_record,
    store_idempotency_record,
)
from app.services.status_normalization import (
    build_status_event_fingerprint,
    can_transition_call_status,
    can_transition_message_status,
    normalize_call_status,
    normalize_message_status,
)
from app.utils.datetime_utils import utc_now
from app.utils.phone import mask_phone_number, normalize_phone_number
from app.utils.redaction import redact_text, redact_value

logger = get_logger(__name__)

JOB_TYPE_PROCESS_INBOUND_SMS = "sms.process_inbound"
JOB_TYPE_SEND_OUTBOUND_SMS = "sms.send_outbound"


@dataclass(frozen=True)
class InboundSmsResult:
    webhook_event_id: uuid.UUID
    is_duplicate: bool
    message_id: uuid.UUID | None
    job_id: uuid.UUID | None
    opted_out_triggered: bool
    ack_twiml: str


@dataclass(frozen=True)
class OutboundCallOperationResult:
    call: Call
    replayed_from_idempotency: bool = False


@dataclass(frozen=True)
class OutboundSmsOperationResult:
    message: Message
    job_id: uuid.UUID | None = None
    replayed_from_idempotency: bool = False


@dataclass(frozen=True)
class StatusCallbackResult:
    entity_type: str
    provider_entity_id: str
    normalized_status: str
    applied: bool
    ignored_reason: str | None
    is_duplicate: bool


class TelephonyService:
    """Orchestrates atomic SMS ingestion, outbound operations, and status callbacks."""

    def __init__(
        self,
        session: Session,
        provider: TelephonyProvider,
        settings: Settings,
    ) -> None:
        self.session = session
        self.provider = provider
        self.settings = settings

    def _get_or_create_lead(self, raw_phone: str) -> Lead:
        phone = normalize_phone_number(raw_phone)
        insert_stmt = (
            pg_insert(Lead)
            .values(
                full_name="Inbound SMS Lead",
                phone_number=phone,
                insurance_category=InsuranceCategory.OTHER,
                lead_status=LeadStatus.NEW,
                outreach_consent=False,
                opted_out=False,
                timezone="UTC",
            )
            .on_conflict_do_nothing(index_elements=["phone_number"])
        )
        self.session.execute(insert_stmt)
        return self.session.execute(select(Lead).where(Lead.phone_number == phone)).scalar_one()

    def _get_or_create_sms_conversation(self, lead: Lead) -> Conversation:
        conv = self.session.execute(
            select(Conversation).where(
                Conversation.lead_id == lead.id,
                Conversation.channel == ConversationChannel.SMS,
                Conversation.status.in_(
                    [ConversationStatus.ACTIVE, ConversationStatus.WAITING_CUSTOMER]
                ),
            )
        ).scalar_one_or_none()
        if conv is not None:
            return conv
        conv = Conversation(
            lead_id=lead.id,
            channel=ConversationChannel.SMS,
            status=ConversationStatus.ACTIVE,
        )
        self.session.add(conv)
        self.session.flush()
        return conv

    def ingest_inbound_sms(
        self,
        event: ParsedSmsEvent,
        *,
        is_simulated: bool,
        signature_valid: bool | None,
    ) -> InboundSmsResult:
        """Atomically persist inbound SMS, webhook event, and one durable outbox job.

        Concurrency guarantee:
        Uses PostgreSQL `INSERT ... ON CONFLICT DO NOTHING RETURNING id` on
        `webhook_events(provider, external_event_id)` as the atomic gatekeeper.
        Simultaneous deliveries of the same `MessageSid` serialize on the unique
        index: exactly ONE transaction receives an inserted row ID and proceeds
        to insert the `messages` row and `outbox_jobs` row in the same transaction;
        all concurrent duplicates atomically increment `duplicate_count` without
        creating duplicate messages, jobs, or replies.
        """
        if not event.message_sid:
            raise ValueError("MessageSid is required for inbound SMS.")
        normalized_from = normalize_phone_number(event.from_number)
        sanitized_meta = redact_value(
            {
                "from": mask_phone_number(normalized_from),
                "num_media": event.num_media,
                "body_length": len(event.body),
                "is_opt_out": is_opt_out_message(event.body),
                "simulated": is_simulated,
            }
        )
        now = utc_now()

        # Step 1: Atomic insert of webhook event.
        evt_insert = (
            pg_insert(WebhookEvent)
            .values(
                provider=event.provider,
                event_type="sms.inbound",
                external_event_id=event.message_sid,
                processing_status=WebhookProcessingStatus.RECEIVED,
                attempt_count=1,
                duplicate_count=0,
                is_simulated=is_simulated,
                signature_valid=signature_valid,
                sanitized_payload=sanitized_meta,
                received_at=now,
            )
            .on_conflict_do_nothing(constraint="uq_webhook_events_provider_event_id")
            .returning(WebhookEvent.id)
        )
        inserted_event_id = self.session.execute(evt_insert).scalar_one_or_none()

        if inserted_event_id is None:
            # Duplicate delivery detected atomically — increment duplicate_count and return.
            existing_event = self.session.execute(
                select(WebhookEvent).where(
                    WebhookEvent.provider == event.provider,
                    WebhookEvent.external_event_id == event.message_sid,
                )
            ).scalar_one()
            existing_event.duplicate_count = (
                WebhookEvent.duplicate_count + 1  # type: ignore[assignment]
            )
            existing_event.last_duplicate_at = now
            self.session.commit()
            logger.info(
                "Duplicate inbound SMS webhook observed",
                extra={
                    "provider": event.provider,
                    "external_event_id": event.message_sid,
                    "is_simulated": is_simulated,
                },
            )
            return InboundSmsResult(
                webhook_event_id=existing_event.id,
                is_duplicate=True,
                message_id=None,
                job_id=None,
                opted_out_triggered=False,
                ack_twiml=self.provider.build_empty_sms_ack_xml(),
            )

        # Step 2: First-time delivery — persist lead, conversation, opt-out, message, and job.
        lead = self._get_or_create_lead(normalized_from)
        opted_out_triggered = False
        if is_opt_out_message(event.body):
            opted_out_triggered = record_opt_out(
                self.session,
                lead=lead,
                source=f"{event.provider}_inbound_sms",
                reason="inbound_stop_keyword",
            )

        conversation = self._get_or_create_sms_conversation(lead)

        msg_insert = (
            pg_insert(Message)
            .values(
                conversation_id=conversation.id,
                direction=MessageDirection.INBOUND,
                provider=event.provider,
                provider_message_id=event.message_sid,
                content=event.body,
                delivery_status=MessageDeliveryStatus.RECEIVED,
                is_simulated=is_simulated,
                created_at=now,
                updated_at=now,
            )
            .on_conflict_do_nothing(constraint="uq_messages_provider_message_id")
            .returning(Message.id)
        )
        message_id = self.session.execute(msg_insert).scalar_one_or_none()
        if message_id is None:
            message_id = self.session.execute(
                select(Message.id).where(
                    Message.provider == event.provider,
                    Message.provider_message_id == event.message_sid,
                )
            ).scalar_one()

        dedup_key = f"{JOB_TYPE_PROCESS_INBOUND_SMS}:{event.provider}:{event.message_sid}"
        job_insert = (
            pg_insert(OutboxJob)
            .values(
                source_event_id=inserted_event_id,
                job_type=JOB_TYPE_PROCESS_INBOUND_SMS,
                deduplication_key=dedup_key,
                payload={
                    "lead_id": str(lead.id),
                    "conversation_id": str(conversation.id),
                    "message_id": str(message_id),
                    "provider": event.provider,
                    "provider_message_id": event.message_sid,
                    "is_simulated": is_simulated,
                    "opted_out_triggered": opted_out_triggered,
                },
                status=OutboxJobStatus.PENDING,
                attempt_count=0,
                max_attempts=self.settings.worker_max_attempts,
                next_attempt_at=now,
                is_simulated=is_simulated,
            )
            .on_conflict_do_nothing(constraint="uq_outbox_jobs_deduplication_key")
            .returning(OutboxJob.id)
        )
        job_id = self.session.execute(job_insert).scalar_one_or_none()

        self.session.commit()
        return InboundSmsResult(
            webhook_event_id=inserted_event_id,
            is_duplicate=False,
            message_id=message_id,
            job_id=job_id,
            opted_out_triggered=opted_out_triggered,
            ack_twiml=self.provider.build_empty_sms_ack_xml(),
        )

    def initiate_outbound_call(
        self,
        *,
        lead_id: uuid.UUID,
        purpose: str,
        caller_id: str,
        idempotency_key: str | None = None,
    ) -> OutboundCallOperationResult:
        """Create a durable call record and initiate an authorized outbound call."""
        lead = self.session.get(Lead, lead_id)
        if lead is None:
            raise NotFoundError(f"Lead {lead_id} was not found.")

        payload_dict = {"lead_id": str(lead_id), "purpose": purpose.strip()}
        req_hash = compute_request_hash(payload_dict)

        if idempotency_key:
            existing_idem = lookup_idempotency_record(
                self.session,
                scope="outbound_call",
                caller_id=caller_id,
                idempotency_key=idempotency_key,
                request_hash=req_hash,
            )
            if existing_idem is not None:
                existing_call = self.session.get(Call, existing_idem.resource_id)
                if existing_call is not None:
                    return OutboundCallOperationResult(
                        call=existing_call,
                        replayed_from_idempotency=True,
                    )

        # Enforce consent, opt-out, live-mode flag, and test-number allowlist.
        authorize_outreach(lead=lead, settings=self.settings, channel="voice")

        # Persist durable call request BEFORE contacting external provider.
        call = Call(
            lead_id=lead.id,
            provider=self.provider.provider_name,
            provider_call_id=None,
            direction=CallDirection.OUTBOUND,
            status=CallStatus.REQUESTED,
            purpose=purpose.strip(),
            is_simulated=self.provider.is_simulated,
            metadata_json={"simulated": self.provider.is_simulated},
        )
        self.session.add(call)
        self.session.flush()

        if idempotency_key:
            store_idempotency_record(
                self.session,
                scope="outbound_call",
                caller_id=caller_id,
                idempotency_key=idempotency_key,
                request_hash=req_hash,
                resource_type="call",
                resource_id=call.id,
                response_snapshot={"call_id": str(call.id)},
            )
        self.session.commit()

        base_url = self.settings.public_webhook_base_url or "http://localhost:8000"
        req = OutboundCallRequest(
            to_number=lead.phone_number,
            from_number=self.settings.twilio_phone_number or "+15005550006",
            callback_url=f"{base_url}/api/v1/webhooks/twilio/voice",
            status_callback_url=f"{base_url}/api/v1/webhooks/twilio/voice/status",
            internal_call_id=str(call.id),
            purpose=purpose.strip(),
        )

        try:
            result = self.provider.initiate_call(req)
            call.provider_call_id = result.provider_call_id
            call.status = normalize_call_status(result.status)
            call.metadata_json = {**(call.metadata_json or {}), **result.metadata}
        except AmbiguousProviderOutcomeError as exc:
            call.status = CallStatus.DELIVERY_UNKNOWN
            call.failure_code = exc.code
            call.failure_reason = redact_text(exc.message)
        except (PermanentProviderError, RetryableProviderError) as exc:
            call.status = CallStatus.FAILED
            call.failure_code = exc.code
            call.failure_reason = redact_text(exc.message)

        self.session.commit()
        self.session.refresh(call)
        return OutboundCallOperationResult(call=call)

    def queue_outbound_sms(
        self,
        *,
        lead_id: uuid.UUID,
        body: str,
        caller_id: str,
        idempotency_key: str | None = None,
        response_engine: str | None = None,
    ) -> OutboundSmsOperationResult:
        """Persist outbound SMS intent and enqueue a durable outbox delivery job."""
        lead = self.session.get(Lead, lead_id)
        if lead is None:
            raise NotFoundError(f"Lead {lead_id} was not found.")

        cleaned_body = body.strip()
        payload_dict = {"lead_id": str(lead_id), "body": cleaned_body}
        req_hash = compute_request_hash(payload_dict)

        if idempotency_key:
            existing_idem = lookup_idempotency_record(
                self.session,
                scope="outbound_sms",
                caller_id=caller_id,
                idempotency_key=idempotency_key,
                request_hash=req_hash,
            )
            if existing_idem is not None:
                existing_msg = self.session.get(Message, existing_idem.resource_id)
                if existing_msg is not None:
                    return OutboundSmsOperationResult(
                        message=existing_msg,
                        replayed_from_idempotency=True,
                    )

        authorize_outreach(lead=lead, settings=self.settings, channel="sms")

        conversation = self._get_or_create_sms_conversation(lead)
        now = utc_now()
        message = Message(
            conversation_id=conversation.id,
            direction=MessageDirection.OUTBOUND,
            provider=self.provider.provider_name,
            provider_message_id=None,
            content=cleaned_body,
            delivery_status=MessageDeliveryStatus.PENDING,
            is_simulated=self.provider.is_simulated,
            response_engine=response_engine,
            created_at=now,
            updated_at=now,
        )
        self.session.add(message)
        self.session.flush()

        dedup_key = f"{JOB_TYPE_SEND_OUTBOUND_SMS}:{message.id}"
        job = OutboxJob(
            job_type=JOB_TYPE_SEND_OUTBOUND_SMS,
            deduplication_key=dedup_key,
            payload={
                "lead_id": str(lead.id),
                "conversation_id": str(conversation.id),
                "message_id": str(message.id),
                "is_simulated": self.provider.is_simulated,
            },
            status=OutboxJobStatus.PENDING,
            attempt_count=0,
            max_attempts=self.settings.worker_max_attempts,
            next_attempt_at=now,
            is_simulated=self.provider.is_simulated,
        )
        self.session.add(job)
        self.session.flush()

        if idempotency_key:
            store_idempotency_record(
                self.session,
                scope="outbound_sms",
                caller_id=caller_id,
                idempotency_key=idempotency_key,
                request_hash=req_hash,
                resource_type="message",
                resource_id=message.id,
                response_snapshot={"message_id": str(message.id), "job_id": str(job.id)},
            )

        self.session.commit()
        self.session.refresh(message)
        return OutboundSmsOperationResult(message=message, job_id=job.id)

    def send_persisted_outbound_sms(self, message: Message, lead: Lead) -> None:
        """Execute provider send for an already-persisted outbound message."""
        base_url = self.settings.public_webhook_base_url or "http://localhost:8000"
        req = OutboundSmsRequest(
            to_number=lead.phone_number,
            body=message.content,
            from_number=self.settings.twilio_phone_number,
            messaging_service_sid=self.settings.twilio_messaging_service_sid,
            status_callback_url=f"{base_url}/api/v1/webhooks/twilio/sms/status",
            internal_message_id=str(message.id),
        )
        result = self.provider.send_sms(req)
        message.provider = result.provider
        message.provider_message_id = result.provider_message_id
        message.delivery_status = normalize_message_status(result.status)
        message.is_simulated = result.is_simulated
        message.updated_at = utc_now()

    def process_call_status_callback(
        self,
        event: ParsedVoiceEvent,
        *,
        is_simulated: bool,
    ) -> StatusCallbackResult:
        """Normalize and apply a call status callback without regressing terminal states."""
        normalized = normalize_call_status(event.raw_status)
        fingerprint = build_status_event_fingerprint(
            provider=event.provider,
            entity_type="call",
            provider_entity_id=event.call_sid,
            raw_status=event.raw_status,
            timestamp=event.timestamp,
            duration_seconds=event.duration_seconds,
        )

        # Deduplicate exact duplicate status callbacks using stable fingerprint.
        evt_insert = (
            pg_insert(ProviderStatusEvent)
            .values(
                provider=event.provider,
                entity_type="call",
                provider_entity_id=event.call_sid,
                event_fingerprint=fingerprint,
                raw_status=event.raw_status,
                normalized_status=normalized.value,
                applied=False,
                duration_seconds=event.duration_seconds,
                is_simulated=is_simulated,
                sanitized_metadata={"simulated": is_simulated},
            )
            .on_conflict_do_nothing(constraint="uq_provider_status_events_fingerprint")
            .returning(ProviderStatusEvent.id)
        )
        status_event_id = self.session.execute(evt_insert).scalar_one_or_none()
        if status_event_id is None:
            self.session.commit()
            return StatusCallbackResult(
                entity_type="call",
                provider_entity_id=event.call_sid,
                normalized_status=normalized.value,
                applied=False,
                ignored_reason="duplicate_status_event",
                is_duplicate=True,
            )

        status_event = self.session.get(ProviderStatusEvent, status_event_id)
        assert status_event is not None

        call = self.session.execute(
            select(Call).where(
                Call.provider == event.provider,
                Call.provider_call_id == event.call_sid,
            )
        ).scalar_one_or_none()
        if call is None:
            status_event.applied = False
            status_event.ignored_reason = "call_not_found"
            self.session.commit()
            return StatusCallbackResult(
                entity_type="call",
                provider_entity_id=event.call_sid,
                normalized_status=normalized.value,
                applied=False,
                ignored_reason="call_not_found",
                is_duplicate=False,
            )

        can_move, reason = can_transition_call_status(call.status, normalized)
        if can_move:
            call.status = normalized
            if normalized == CallStatus.COMPLETED:
                call.completed_at = utc_now()
            if event.duration_seconds is not None and event.duration_seconds >= 0:
                call.duration_seconds = event.duration_seconds
            status_event.applied = True
        else:
            status_event.applied = False
            status_event.ignored_reason = reason

        self.session.commit()
        return StatusCallbackResult(
            entity_type="call",
            provider_entity_id=event.call_sid,
            normalized_status=normalized.value,
            applied=can_move,
            ignored_reason=reason,
            is_duplicate=False,
        )

    def process_message_status_callback(
        self,
        event: ParsedSmsEvent,
        *,
        is_simulated: bool,
    ) -> StatusCallbackResult:
        """Normalize and apply an SMS delivery status callback monotonically."""
        raw_status = event.raw_status or "delivery_unknown"
        normalized = normalize_message_status(raw_status)
        fingerprint = build_status_event_fingerprint(
            provider=event.provider,
            entity_type="message",
            provider_entity_id=event.message_sid,
            raw_status=raw_status,
            error_code=event.error_code,
        )

        evt_insert = (
            pg_insert(ProviderStatusEvent)
            .values(
                provider=event.provider,
                entity_type="message",
                provider_entity_id=event.message_sid,
                event_fingerprint=fingerprint,
                raw_status=raw_status,
                normalized_status=normalized.value,
                applied=False,
                error_code=event.error_code,
                error_message=redact_text(event.error_message) if event.error_message else None,
                is_simulated=is_simulated,
                sanitized_metadata={"simulated": is_simulated},
            )
            .on_conflict_do_nothing(constraint="uq_provider_status_events_fingerprint")
            .returning(ProviderStatusEvent.id)
        )
        status_event_id = self.session.execute(evt_insert).scalar_one_or_none()
        if status_event_id is None:
            self.session.commit()
            return StatusCallbackResult(
                entity_type="message",
                provider_entity_id=event.message_sid,
                normalized_status=normalized.value,
                applied=False,
                ignored_reason="duplicate_status_event",
                is_duplicate=True,
            )

        status_event = self.session.get(ProviderStatusEvent, status_event_id)
        assert status_event is not None

        message = self.session.execute(
            select(Message).where(
                Message.provider == event.provider,
                Message.provider_message_id == event.message_sid,
            )
        ).scalar_one_or_none()
        if message is None:
            status_event.applied = False
            status_event.ignored_reason = "message_not_found"
            self.session.commit()
            return StatusCallbackResult(
                entity_type="message",
                provider_entity_id=event.message_sid,
                normalized_status=normalized.value,
                applied=False,
                ignored_reason="message_not_found",
                is_duplicate=False,
            )

        can_move, reason = can_transition_message_status(message.delivery_status, normalized)
        if can_move:
            message.delivery_status = normalized
            if event.error_code:
                message.failure_code = event.error_code
            if event.error_message:
                message.failure_reason = redact_text(event.error_message)
            message.updated_at = utc_now()
            status_event.applied = True
        else:
            status_event.applied = False
            status_event.ignored_reason = reason

        self.session.commit()
        return StatusCallbackResult(
            entity_type="message",
            provider_entity_id=event.message_sid,
            normalized_status=normalized.value,
            applied=can_move,
            ignored_reason=reason,
            is_duplicate=False,
        )


def get_telephony_health_summary(session: Session, settings: Settings) -> dict[str, Any]:
    """Compute real operational metrics directly from PostgreSQL tables."""
    total_events = session.execute(select(func.count(WebhookEvent.id))).scalar_one()
    duplicate_observations = session.execute(
        select(func.coalesce(func.sum(WebhookEvent.duplicate_count), 0))
    ).scalar_one()
    pending_jobs = session.execute(
        select(func.count(OutboxJob.id)).where(OutboxJob.status == OutboxJobStatus.PENDING)
    ).scalar_one()
    completed_jobs = session.execute(
        select(func.count(OutboxJob.id)).where(OutboxJob.status == OutboxJobStatus.COMPLETED)
    ).scalar_one()
    failed_jobs = session.execute(
        select(func.count(OutboxJob.id)).where(
            OutboxJob.status.in_([OutboxJobStatus.FAILED, OutboxJobStatus.DEAD_LETTER])
        )
    ).scalar_one()
    unknown_calls = session.execute(
        select(func.count(Call.id)).where(Call.status == CallStatus.DELIVERY_UNKNOWN)
    ).scalar_one()
    unknown_messages = session.execute(
        select(func.count(Message.id)).where(
            Message.delivery_status == MessageDeliveryStatus.DELIVERY_UNKNOWN
        )
    ).scalar_one()

    return {
        "mode": "demo" if settings.demo_mode else "live",
        "provider": settings.telephony_provider,
        "live_outreach_enabled": settings.effective_live_outreach_enabled,
        "webhook_signature_validation": settings.webhook_signature_validation,
        "webhook_events": {
            "accepted_unique_events": total_events,
            "duplicate_deliveries_observed": int(duplicate_observations),
            "incoming_events_total": total_events + int(duplicate_observations),
        },
        "jobs": {
            "pending": pending_jobs,
            "completed": completed_jobs,
            "failed_or_dead_letter": failed_jobs,
        },
        "uncertain_outcomes": {
            "calls": unknown_calls,
            "messages": unknown_messages,
            "total": unknown_calls + unknown_messages,
        },
    }
