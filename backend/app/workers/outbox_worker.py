"""Durable PostgreSQL-backed transactional outbox worker.

Guarantees:
- Atomic job claiming using `SELECT ... FOR UPDATE SKIP LOCKED`.
- Expired lease recovery with unique `lock_token` fencing so stale workers
  cannot overwrite results written by a newer lease owner.
- No long database transactions held during external telephony API calls.
- Opt-out recheck immediately before sending outbound SMS.
- Bounded exponential backoff and dead-letter terminal state.
- Conservative handling of ambiguous external outcomes (no blind retries).
"""

from __future__ import annotations

import os
import signal
import socket
import threading
import uuid
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import and_, or_, select, update
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.logging import configure_logging, get_logger
from app.db.session import build_engine, build_session_factory
from app.integrations.llm.base import LLMProvider
from app.integrations.llm.factory import build_llm_provider
from app.integrations.telephony.base import TelephonyProvider
from app.integrations.telephony.exceptions import (
    AmbiguousProviderOutcomeError,
    PermanentProviderError,
    RetryableProviderError,
)
from app.integrations.telephony.factory import build_telephony_provider
from app.models import (
    Lead,
    Message,
    MessageDeliveryStatus,
    OutboxJob,
    OutboxJobStatus,
    WebhookEvent,
    WebhookProcessingStatus,
)
from app.services.ai.orchestration import AiOrchestrationService
from app.services.status_normalization import normalize_message_status
from app.services.telephony_service import (
    JOB_TYPE_PROCESS_INBOUND_SMS,
    JOB_TYPE_SEND_OUTBOUND_SMS,
    TelephonyService,
)
from app.utils.datetime_utils import utc_now
from app.utils.redaction import redact_text

logger = get_logger(__name__)


@dataclass(frozen=True)
class ClaimedJob:
    id: uuid.UUID
    job_type: str
    deduplication_key: str
    payload: dict
    source_event_id: uuid.UUID | None
    attempt_count: int
    max_attempts: int
    lock_token: uuid.UUID
    is_simulated: bool


def compute_backoff_seconds(attempt_count: int, base_seconds: float = 2.0) -> float:
    """Bounded exponential backoff capped at 300 seconds."""
    return min(base_seconds * (2 ** max(attempt_count - 1, 0)), 300.0)


class OutboxWorker:
    """Single-threaded or multi-instance safe PostgreSQL outbox consumer."""

    def __init__(
        self,
        *,
        session_factory: sessionmaker[Session],
        provider: TelephonyProvider,
        settings: Settings,
        llm_provider: LLMProvider | None = None,
        worker_id: str | None = None,
    ) -> None:
        self.session_factory = session_factory
        self.provider = provider
        self.settings = settings
        self.llm_provider = llm_provider or build_llm_provider(settings)
        self.worker_id = worker_id or f"{socket.gethostname()}-{os.getpid()}"
        self._stop_event = threading.Event()

    def request_stop(self) -> None:
        self._stop_event.set()

    def claim_next_job(self) -> ClaimedJob | None:
        """Atomically claim one eligible pending/retry/expired-lease job."""
        now = utc_now()
        lease_expires = now + timedelta(seconds=self.settings.worker_lease_seconds)
        lock_token = uuid.uuid4()

        with self.session_factory() as session:
            stmt = (
                select(OutboxJob)
                .where(
                    or_(
                        and_(
                            OutboxJob.status.in_([OutboxJobStatus.PENDING, OutboxJobStatus.FAILED]),
                            OutboxJob.next_attempt_at <= now,
                            OutboxJob.attempt_count < OutboxJob.max_attempts,
                        ),
                        and_(
                            OutboxJob.status == OutboxJobStatus.LEASED,
                            OutboxJob.lease_expires_at <= now,
                            OutboxJob.attempt_count < OutboxJob.max_attempts,
                        ),
                    )
                )
                .order_by(OutboxJob.next_attempt_at.asc(), OutboxJob.created_at.asc())
                .limit(1)
                .with_for_update(skip_locked=True)
            )
            job = session.execute(stmt).scalar_one_or_none()
            if job is None:
                return None

            job.status = OutboxJobStatus.LEASED
            job.attempt_count += 1
            job.locked_by = self.worker_id
            job.locked_at = now
            job.lease_expires_at = lease_expires
            job.lock_token = lock_token
            session.commit()

            return ClaimedJob(
                id=job.id,
                job_type=job.job_type,
                deduplication_key=job.deduplication_key,
                payload=dict(job.payload or {}),
                source_event_id=job.source_event_id,
                attempt_count=job.attempt_count,
                max_attempts=job.max_attempts,
                lock_token=lock_token,
                is_simulated=job.is_simulated,
            )

    def _complete_job(self, claimed: ClaimedJob) -> bool:
        """Mark job completed ONLY if `lock_token` still matches this worker's lease."""
        now = utc_now()
        with self.session_factory() as session:
            result = session.execute(
                update(OutboxJob)
                .where(
                    OutboxJob.id == claimed.id,
                    OutboxJob.lock_token == claimed.lock_token,
                )
                .values(
                    status=OutboxJobStatus.COMPLETED,
                    lease_expires_at=None,
                    locked_by=None,
                    locked_at=None,
                    lock_token=None,
                    last_error=None,
                    updated_at=now,
                )
            )
            updated = (result.rowcount or 0) == 1
            if updated and claimed.source_event_id is not None:
                evt = session.get(WebhookEvent, claimed.source_event_id)
                if evt is not None:
                    evt.processing_status = WebhookProcessingStatus.PROCESSED
                    evt.processed_at = now
            session.commit()
            return updated

    def _fail_job(
        self,
        claimed: ClaimedJob,
        *,
        error_message: str,
        permanent: bool,
    ) -> bool:
        """Schedule retry with exponential backoff or move to dead-letter state."""
        now = utc_now()
        sanitized_error = redact_text(error_message)[:1000]
        exhausted = claimed.attempt_count >= claimed.max_attempts
        if permanent or exhausted:
            next_status = OutboxJobStatus.DEAD_LETTER
            next_attempt = now
        else:
            next_status = OutboxJobStatus.FAILED
            delay = compute_backoff_seconds(
                claimed.attempt_count,
                self.settings.worker_backoff_base_seconds,
            )
            next_attempt = now + timedelta(seconds=delay)

        with self.session_factory() as session:
            result = session.execute(
                update(OutboxJob)
                .where(
                    OutboxJob.id == claimed.id,
                    OutboxJob.lock_token == claimed.lock_token,
                )
                .values(
                    status=next_status,
                    next_attempt_at=next_attempt,
                    lease_expires_at=None,
                    locked_by=None,
                    locked_at=None,
                    lock_token=None,
                    last_error=sanitized_error,
                    updated_at=now,
                )
            )
            updated = (result.rowcount or 0) == 1
            if updated and next_status == OutboxJobStatus.DEAD_LETTER and claimed.source_event_id:
                evt = session.get(WebhookEvent, claimed.source_event_id)
                if evt is not None:
                    evt.processing_status = WebhookProcessingStatus.FAILED
                    evt.processed_at = now
            session.commit()
            return updated

    def _handle_process_inbound_sms(self, claimed: ClaimedJob) -> None:
        """Route inbound SMS through Phase 3 AiOrchestrationService (no long DB txn)."""
        message_id = uuid.UUID(claimed.payload["message_id"])
        lead_id = uuid.UUID(claimed.payload["lead_id"])
        conversation_id = uuid.UUID(claimed.payload["conversation_id"])
        opted_out_triggered = bool(claimed.payload.get("opted_out_triggered", False))

        orchestrator = AiOrchestrationService(
            session_factory=self.session_factory,
            llm_provider=self.llm_provider,
            settings=self.settings,
            outbox_simulated=claimed.is_simulated or self.provider.is_simulated,
        )
        orchestrator.process_inbound_message(
            conversation_id=conversation_id,
            lead_id=lead_id,
            inbound_message_id=message_id,
            source_event_id=claimed.source_event_id,
            opted_out_triggered=opted_out_triggered,
        )

    def _handle_send_outbound_sms(self, claimed: ClaimedJob) -> None:
        """Persist send intent, recheck opt-out, and send outside long DB transactions."""
        message_id = uuid.UUID(claimed.payload["message_id"])
        lead_id = uuid.UUID(claimed.payload["lead_id"])
        is_opt_out_confirmation = bool(claimed.payload.get("is_opt_out_confirmation", False))

        # Phase A: Short DB transaction — load, recheck suppression, mark SENDING.
        with self.session_factory() as session:
            message = session.get(Message, message_id)
            lead = session.get(Lead, lead_id)
            if message is None or lead is None:
                raise PermanentProviderError(
                    "Outbound message or lead missing.",
                    provider=self.provider.provider_name,
                    code="MISSING_ENTITY",
                )

            if message.delivery_status in (
                MessageDeliveryStatus.QUEUED,
                MessageDeliveryStatus.SENT,
                MessageDeliveryStatus.DELIVERED,
            ):
                return

            if message.delivery_status == MessageDeliveryStatus.DELIVERY_UNKNOWN:
                # Never blindly re-send an ambiguous outcome.
                raise PermanentProviderError(
                    "Previous send outcome is unknown; manual reconciliation required.",
                    provider=self.provider.provider_name,
                    code="OUTCOME_UNKNOWN",
                )

            if lead.opted_out and not is_opt_out_confirmation:
                message.delivery_status = MessageDeliveryStatus.FAILED
                message.failure_code = "SUPPRESSED_OPT_OUT"
                message.failure_reason = "Suppressed before send because lead opted out."
                message.updated_at = utc_now()
                session.commit()
                return

            if (
                self.settings.is_live_telephony
                and not self.settings.effective_live_outreach_enabled
            ):
                message.delivery_status = MessageDeliveryStatus.FAILED
                message.failure_code = "LIVE_OUTREACH_DISABLED"
                message.failure_reason = "Live outreach disabled before provider dispatch."
                message.updated_at = utc_now()
                session.commit()
                raise PermanentProviderError(
                    "Live outreach disabled.",
                    provider=self.provider.provider_name,
                    code="LIVE_OUTREACH_DISABLED",
                )

            message.delivery_status = MessageDeliveryStatus.SENDING
            message.updated_at = utc_now()
            to_number = lead.phone_number
            body = message.content
            session.commit()

        # Phase B: External provider call (NO DB transaction held open).
        telephony_error: Exception | None = None
        provider_result = None
        try:
            with self.session_factory() as temp_session:
                # Build lightweight request using detached values.
                svc = TelephonyService(temp_session, self.provider, self.settings)
                from app.integrations.telephony.schemas import OutboundSmsRequest

                base_url = self.settings.public_webhook_base_url or "http://localhost:8000"
                provider_result = svc.provider.send_sms(
                    OutboundSmsRequest(
                        to_number=to_number,
                        body=body,
                        from_number=self.settings.twilio_phone_number,
                        messaging_service_sid=self.settings.twilio_messaging_service_sid,
                        status_callback_url=f"{base_url}/api/v1/webhooks/twilio/sms/status",
                        internal_message_id=str(message_id),
                    )
                )
        except Exception as exc:
            telephony_error = exc

        # Phase C: Short DB transaction — persist outcome conservatively.
        with self.session_factory() as session:
            msg = session.get(Message, message_id)
            if msg is None:
                return
            now = utc_now()
            if telephony_error is None and provider_result is not None:
                msg.provider = provider_result.provider
                msg.provider_message_id = provider_result.provider_message_id
                msg.delivery_status = normalize_message_status(provider_result.status)
                msg.is_simulated = provider_result.is_simulated
                msg.updated_at = now
                session.commit()
                return

            if isinstance(telephony_error, AmbiguousProviderOutcomeError):
                msg.delivery_status = MessageDeliveryStatus.DELIVERY_UNKNOWN
                msg.failure_code = telephony_error.code or "OUTCOME_UNKNOWN"
                msg.failure_reason = redact_text(telephony_error.message)
                msg.updated_at = now
                session.commit()
                raise telephony_error

            if isinstance(telephony_error, RetryableProviderError):
                msg.delivery_status = MessageDeliveryStatus.PENDING
                msg.failure_code = telephony_error.code
                msg.failure_reason = redact_text(telephony_error.message)
                msg.updated_at = now
                session.commit()
                raise telephony_error

            msg.delivery_status = MessageDeliveryStatus.FAILED
            msg.failure_code = getattr(telephony_error, "code", "PROVIDER_ERROR")
            msg.failure_reason = redact_text(str(telephony_error))
            msg.updated_at = now
            session.commit()
            raise telephony_error  # type: ignore[misc]

    def process_one(self) -> bool:
        """Claim and process a single job. Returns True if a job was claimed."""
        claimed = self.claim_next_job()
        if claimed is None:
            return False

        logger.info(
            "Worker claimed outbox job",
            extra={
                "worker_id": self.worker_id,
                "job_id": str(claimed.id),
                "job_type": claimed.job_type,
                "attempt": claimed.attempt_count,
                "is_simulated": claimed.is_simulated,
            },
        )
        try:
            if claimed.job_type == JOB_TYPE_PROCESS_INBOUND_SMS:
                self._handle_process_inbound_sms(claimed)
            elif claimed.job_type == JOB_TYPE_SEND_OUTBOUND_SMS:
                self._handle_send_outbound_sms(claimed)
            else:
                raise PermanentProviderError(
                    f"Unsupported job_type: {claimed.job_type}",
                    provider=self.provider.provider_name,
                    code="UNKNOWN_JOB_TYPE",
                )
        except AmbiguousProviderOutcomeError as exc:
            self._fail_job(claimed, error_message=exc.message, permanent=True)
            return True
        except PermanentProviderError as exc:
            self._fail_job(claimed, error_message=exc.message, permanent=True)
            return True
        except RetryableProviderError as exc:
            self._fail_job(claimed, error_message=exc.message, permanent=False)
            return True
        except Exception as exc:
            self._fail_job(claimed, error_message=f"{type(exc).__name__}: {exc}", permanent=False)
            return True

        updated = self._complete_job(claimed)
        if not updated:
            logger.warning(
                "Skipped completion because lease token changed (expired worker fenced)",
                extra={"worker_id": self.worker_id, "job_id": str(claimed.id)},
            )
        return True

    def drain(self, max_jobs: int = 100) -> int:
        """Process currently available jobs up to `max_jobs` (useful for tests & demos)."""
        processed = 0
        while processed < max_jobs and not self._stop_event.is_set():
            if not self.process_one():
                break
            processed += 1
        return processed

    def run_forever(self) -> None:
        """Continuously poll for jobs until stopped by SIGTERM/SIGINT."""
        logger.info(
            "Outbox worker started",
            extra={
                "worker_id": self.worker_id,
                "mode": "demo" if self.settings.demo_mode else "live",
                "provider": self.provider.provider_name,
            },
        )
        while not self._stop_event.is_set():
            did_work = self.process_one()
            if not did_work:
                self._stop_event.wait(self.settings.worker_poll_interval_seconds)
        logger.info("Outbox worker stopped gracefully", extra={"worker_id": self.worker_id})


def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    engine = build_engine(settings)
    session_factory = build_session_factory(engine)
    provider = build_telephony_provider(settings)
    worker = OutboxWorker(
        session_factory=session_factory,
        provider=provider,
        settings=settings,
    )

    def _handle_signal(signum: int, _frame: object) -> None:
        logger.info("Received shutdown signal", extra={"signal": signum})
        worker.request_stop()

    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)

    try:
        worker.run_forever()
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
