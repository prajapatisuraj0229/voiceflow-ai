"""Deterministic offline MockCRMProvider for DEMO MODE and regression tests.

Stores contacts in-memory scoped to the provider instance and marks all records
`is_simulated=True`. Never makes network calls or pretends to be live HubSpot.
"""

from __future__ import annotations

import hashlib
from typing import Any

from app.integrations.crm.base import CRMProvider
from app.integrations.crm.exceptions import (
    CRMAmbiguousOutcomeError,
    CRMAuthError,
    CRMConflictError,
    CRMRateLimitError,
    CRMUnavailableError,
)
from app.integrations.crm.schemas import CRMContactPayload, CRMContactRecord, CRMSyncResult


class MockCRMProvider(CRMProvider):
    provider_name = "mock"
    is_simulated = True

    def __init__(self) -> None:
        self._contacts: dict[str, dict[str, Any]] = {}
        self._failure_mode: str | None = None

    def set_failure_mode(self, mode: str | None) -> None:
        """Test helper: 'auth', 'rate_limit', 'ambiguous', 'conflict', 'unavailable'."""
        self._failure_mode = mode

    def _maybe_fail(self) -> None:
        if self._failure_mode == "auth":
            raise CRMAuthError("Simulated CRM invalid token.", provider=self.provider_name)
        if self._failure_mode == "rate_limit":
            raise CRMRateLimitError(
                "Simulated CRM rate limit.",
                provider=self.provider_name,
                retry_after_seconds=30,
            )
        if self._failure_mode == "ambiguous":
            raise CRMAmbiguousOutcomeError(provider=self.provider_name)
        if self._failure_mode == "conflict":
            raise CRMConflictError("Simulated CRM contact conflict.", provider=self.provider_name)
        if self._failure_mode == "unavailable":
            raise CRMUnavailableError(provider=self.provider_name)

    def _make_id(self, lead_id: str) -> str:
        digest = hashlib.sha256(lead_id.encode("utf-8")).hexdigest()[:16].upper()
        return f"MOCKHS-{digest}"

    def search_contact(
        self,
        *,
        email: str | None = None,
        phone_number: str | None = None,
    ) -> list[CRMContactRecord]:
        matches: list[CRMContactRecord] = []
        for ext_id, props in self._contacts.items():
            if (
                email
                and props.get("email") == email
                or phone_number
                and props.get("phone") == phone_number
            ):
                matches.append(
                    CRMContactRecord(
                        provider=self.provider_name,
                        external_id=ext_id,
                        properties=dict(props),
                        is_simulated=True,
                    )
                )
        return matches

    def get_contact(self, external_id: str) -> CRMContactRecord | None:
        props = self._contacts.get(external_id)
        if props is None:
            return None
        return CRMContactRecord(
            provider=self.provider_name,
            external_id=external_id,
            properties=dict(props),
            is_simulated=True,
        )

    def create_contact(self, payload: CRMContactPayload) -> CRMContactRecord:
        self._maybe_fail()
        ext_id = self._make_id(payload.lead_id)
        props = {
            "voiceflow_lead_id": payload.lead_id,
            "firstname": payload.first_name,
            "lastname": payload.last_name,
            "phone": payload.phone_number,
            "email": payload.email,
            "insurance_category": payload.insurance_category,
            "lead_status": payload.lead_status,
            **payload.custom_properties,
        }
        self._contacts[ext_id] = props
        return CRMContactRecord(
            provider=self.provider_name,
            external_id=ext_id,
            properties=dict(props),
            is_simulated=True,
        )

    def update_contact(
        self,
        external_id: str,
        payload: CRMContactPayload,
    ) -> CRMContactRecord:
        self._maybe_fail()
        existing = self._contacts.get(external_id, {})
        updated = {
            **existing,
            "firstname": payload.first_name,
            "lastname": payload.last_name,
            "phone": payload.phone_number,
            "email": payload.email,
            "insurance_category": payload.insurance_category,
            "lead_status": payload.lead_status,
            **payload.custom_properties,
        }
        self._contacts[external_id] = updated
        return CRMContactRecord(
            provider=self.provider_name,
            external_id=external_id,
            properties=dict(updated),
            is_simulated=True,
        )

    def sync_lead(
        self,
        payload: CRMContactPayload,
        *,
        known_external_id: str | None = None,
    ) -> CRMSyncResult:
        if known_external_id and known_external_id in self._contacts:
            rec = self.update_contact(known_external_id, payload)
            return CRMSyncResult(
                provider=self.provider_name,
                external_id=rec.external_id,
                action="updated",
                is_simulated=True,
                properties=rec.properties,
            )

        matches = self.search_contact(email=payload.email, phone_number=payload.phone_number)
        if len(matches) == 1:
            rec = self.update_contact(matches[0].external_id, payload)
            return CRMSyncResult(
                provider=self.provider_name,
                external_id=rec.external_id,
                action="reconciled",
                is_simulated=True,
                properties=rec.properties,
            )
        if len(matches) > 1:
            raise CRMConflictError(
                "Ambiguous CRM match: multiple contacts share phone/email; review required.",
                provider=self.provider_name,
            )

        rec = self.create_contact(payload)
        return CRMSyncResult(
            provider=self.provider_name,
            external_id=rec.external_id,
            action="created",
            is_simulated=True,
            properties=rec.properties,
        )

    def list_contacts(self) -> list[CRMContactRecord]:
        return [
            CRMContactRecord(
                provider=self.provider_name,
                external_id=ext_id,
                properties=dict(props),
                is_simulated=True,
            )
            for ext_id, props in self._contacts.items()
        ]
