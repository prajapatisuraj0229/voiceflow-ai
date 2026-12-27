"""CRM synchronization and reconciliation services."""

from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.integrations.crm.base import CRMProvider
from app.integrations.crm.exceptions import (
    CRMAmbiguousOutcomeError,
    CRMAuthError,
    CRMConflictError,
    CRMRateLimitError,
    CRMUnavailableError,
)
from app.integrations.crm.schemas import CRMContactPayload
from app.models import CrmSyncRecord, CrmSyncStatus, Lead
from app.services.activity_service import record_lead_activity
from app.utils.datetime_utils import utc_now
from app.utils.redaction import redact_text


def _split_name(full_name: str) -> tuple[str, str]:
    parts = full_name.strip().split(maxsplit=1)
    if not parts:
        return ("Customer", "")
    if len(parts) == 1:
        return (parts[0], "")
    return (parts[0], parts[1])


def build_crm_payload(lead: Lead) -> tuple[CRMContactPayload, str]:
    first_name, last_name = _split_name(lead.full_name)
    payload = CRMContactPayload(
        lead_id=str(lead.id),
        first_name=first_name,
        last_name=last_name,
        phone_number=lead.phone_number,
        email=lead.email,
        insurance_category=lead.insurance_category.value,
        lead_status=lead.lead_status.value,
        custom_properties={
            "voiceflow_lead_id": str(lead.id),
            "insurance_category": lead.insurance_category.value,
            "voiceflow_lead_status": lead.lead_status.value,
        },
    )
    canonical = json.dumps(
        {
            "first_name": first_name,
            "last_name": last_name,
            "phone_number": lead.phone_number,
            "email": lead.email,
            "insurance_category": lead.insurance_category.value,
            "lead_status": lead.lead_status.value,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    payload_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return payload, payload_hash


@dataclass(frozen=True)
class SyncOutcome:
    record: CrmSyncRecord
    action: (
        str  # "created" | "updated" | "reconciled" | "skipped_unchanged" | "failed" | "conflict"
    )


class CrmSynchronizationService:
    """Handles idempotent, versioned lead-to-CRM contact synchronization."""

    def __init__(self, session: Session, provider: CRMProvider) -> None:
        self.session = session
        self.provider = provider

    def _ensure_sync_record(self, lead_id: uuid.UUID) -> CrmSyncRecord:
        stmt = (
            pg_insert(CrmSyncRecord)
            .values(
                lead_id=lead_id,
                provider=self.provider.provider_name,
                sync_status=CrmSyncStatus.PENDING,
                is_simulated=self.provider.is_simulated,
            )
            .on_conflict_do_nothing(constraint="uq_crm_sync_lead_provider")
        )
        self.session.execute(stmt)
        return self.session.execute(
            select(CrmSyncRecord).where(
                CrmSyncRecord.lead_id == lead_id,
                CrmSyncRecord.provider == self.provider.provider_name,
            )
        ).scalar_one()

    def sync_lead(self, lead_id: uuid.UUID, *, force: bool = False) -> SyncOutcome:
        lead = self.session.get(Lead, lead_id)
        if lead is None:
            raise NotFoundError(f"Lead {lead_id} was not found.")

        record = self._ensure_sync_record(lead.id)
        payload, payload_hash = build_crm_payload(lead)

        # Skip unnecessary repeated updates when payload fingerprint is unchanged.
        if (
            not force
            and record.sync_status == CrmSyncStatus.SYNCED
            and record.last_payload_hash == payload_hash
            and record.external_record_id is not None
        ):
            return SyncOutcome(record=record, action="skipped_unchanged")

        now = utc_now()
        record.attempt_count += 1
        record.is_simulated = self.provider.is_simulated

        try:
            result = self.provider.sync_lead(
                payload,
                known_external_id=record.external_record_id,
            )
        except CRMAmbiguousOutcomeError as exc:
            # Reconcile before ever retrying a create.
            record.sync_status = CrmSyncStatus.CONFLICT
            record.last_error = redact_text(exc.message)
            record_lead_activity(
                self.session,
                lead_id=lead.id,
                event_type="CrmSyncAmbiguous",
                source=self.provider.provider_name,
                operation_id=str(record.id),
                description=(
                    "CRM contact creation outcome ambiguous; manual reconciliation required."
                ),
                metadata={"is_simulated": self.provider.is_simulated},
            )
            self.session.commit()
            return SyncOutcome(record=record, action="conflict")
        except CRMConflictError as exc:
            record.sync_status = CrmSyncStatus.CONFLICT
            record.last_error = redact_text(exc.message)
            record_lead_activity(
                self.session,
                lead_id=lead.id,
                event_type="CrmSyncConflict",
                source=self.provider.provider_name,
                operation_id=str(record.id),
                description="CRM contact match conflict; human review required.",
                metadata={"is_simulated": self.provider.is_simulated},
            )
            self.session.commit()
            return SyncOutcome(record=record, action="conflict")
        except (CRMAuthError, CRMUnavailableError, CRMRateLimitError) as exc:
            record.sync_status = CrmSyncStatus.FAILED
            record.last_error = redact_text(exc.message)
            if exc.retryable:
                delay = exc.retry_after_seconds or min(2 ** min(record.attempt_count, 6), 300)
                record.next_retry_at = now + timedelta(seconds=delay)
            else:
                record.next_retry_at = None
            record_lead_activity(
                self.session,
                lead_id=lead.id,
                event_type="CrmSyncFailed",
                source=self.provider.provider_name,
                operation_id=str(record.id),
                description=f"CRM synchronization failed ({exc.code}).",
                metadata={"retryable": exc.retryable, "is_simulated": self.provider.is_simulated},
            )
            self.session.commit()
            return SyncOutcome(record=record, action="failed")

        record.external_record_id = result.external_id
        record.sync_status = CrmSyncStatus.SYNCED
        record.last_synced_at = now
        record.last_payload_hash = payload_hash
        record.last_synced_version += 1
        record.next_retry_at = None
        record.last_error = None

        record_lead_activity(
            self.session,
            lead_id=lead.id,
            event_type="CrmSyncCompleted",
            source=self.provider.provider_name,
            operation_id=result.external_id,
            description=(
                f"CRM contact {result.action} ({result.provider}, simulated={result.is_simulated})."
            ),
            metadata={"action": result.action, "is_simulated": result.is_simulated},
        )
        self.session.commit()
        self.session.refresh(record)
        return SyncOutcome(record=record, action=result.action)
