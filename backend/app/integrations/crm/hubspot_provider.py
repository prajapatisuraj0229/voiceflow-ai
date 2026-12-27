"""HubSpot REST API v3 CRM provider adapter (LIVE MODE ONLY).

Uses Private App Bearer Token authentication (`HUBSPOT_ACCESS_TOKEN`).
Never silently falls back to mock success on errors.
"""

from __future__ import annotations

from typing import Any

import httpx

from app.integrations.crm.base import CRMProvider
from app.integrations.crm.exceptions import (
    CRMAmbiguousOutcomeError,
    CRMAuthError,
    CRMConflictError,
    CRMRateLimitError,
    CRMUnavailableError,
)
from app.integrations.crm.schemas import CRMContactPayload, CRMContactRecord, CRMSyncResult


def _build_properties(
    payload: CRMContactPayload,
    *,
    allowed_custom_properties: frozenset[str],
) -> dict[str, str]:
    """Map standard HubSpot properties + only verified existing custom properties."""
    props: dict[str, str] = {
        "firstname": payload.first_name,
        "lastname": payload.last_name,
        "phone": payload.phone_number,
    }
    if payload.email:
        props["email"] = payload.email
    for key, value in payload.custom_properties.items():
        if key in allowed_custom_properties:
            props[key] = value
    return props


class HubSpotCRMProvider(CRMProvider):
    provider_name = "hubspot"
    is_simulated = False

    def __init__(
        self,
        *,
        access_token: str,
        base_url: str = "https://api.hubapi.com",
        timeout_seconds: float = 15.0,
    ) -> None:
        if not access_token:
            raise CRMAuthError("HUBSPOT_ACCESS_TOKEN is required for HubSpot live mode.")
        self._base_url = base_url.rstrip("/")
        self._headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
        }
        self._timeout = timeout_seconds
        self._known_custom_properties: frozenset[str] | None = None

    def _handle_response_error(self, response: httpx.Response, *, is_create: bool = False) -> None:
        if response.status_code < 400:
            return
        if response.status_code in (401, 403):
            raise CRMAuthError(
                f"HubSpot auth failed ({response.status_code}).",
                provider=self.provider_name,
            )
        if response.status_code == 409:
            raise CRMConflictError(
                "HubSpot contact conflict (duplicate unique property).",
                provider=self.provider_name,
            )
        if response.status_code == 429:
            retry_after_raw = response.headers.get("Retry-After")
            retry_after = (
                int(retry_after_raw) if retry_after_raw and retry_after_raw.isdigit() else None
            )
            raise CRMRateLimitError(
                "HubSpot rate limit exceeded.",
                provider=self.provider_name,
                retry_after_seconds=retry_after,
            )
        if response.status_code == 504 and is_create:
            raise CRMAmbiguousOutcomeError(provider=self.provider_name)
        raise CRMUnavailableError(
            f"HubSpot API error ({response.status_code}).",
            provider=self.provider_name,
        )

    def _fetch_existing_custom_properties(self, client: httpx.Client) -> frozenset[str]:
        if self._known_custom_properties is not None:
            return self._known_custom_properties
        resp = client.get(
            f"{self._base_url}/crm/v3/properties/contacts",
            headers=self._headers,
        )
        self._handle_response_error(resp)
        names = frozenset(item.get("name", "") for item in resp.json().get("results", []))
        self._known_custom_properties = names
        return names

    def search_contact(
        self,
        *,
        email: str | None = None,
        phone_number: str | None = None,
    ) -> list[CRMContactRecord]:
        filters: list[dict[str, str]] = []
        if email:
            filters.append({"propertyName": "email", "operator": "EQ", "value": email})
        if phone_number:
            filters.append({"propertyName": "phone", "operator": "EQ", "value": phone_number})
        if not filters:
            return []

        body = {
            "filterGroups": [{"filters": [f]} for f in filters],
            "properties": ["firstname", "lastname", "email", "phone"],
            "limit": 5,
        }
        try:
            with httpx.Client(timeout=self._timeout) as client:
                resp = client.post(
                    f"{self._base_url}/crm/v3/objects/contacts/search",
                    headers=self._headers,
                    json=body,
                )
        except httpx.TimeoutException as exc:
            raise CRMUnavailableError(
                "HubSpot search timed out.", provider=self.provider_name
            ) from exc
        self._handle_response_error(resp)
        results = resp.json().get("results", [])
        return [
            CRMContactRecord(
                provider=self.provider_name,
                external_id=str(item["id"]),
                properties=dict(item.get("properties") or {}),
                is_simulated=False,
            )
            for item in results
        ]

    def get_contact(self, external_id: str) -> CRMContactRecord | None:
        try:
            with httpx.Client(timeout=self._timeout) as client:
                resp = client.get(
                    f"{self._base_url}/crm/v3/objects/contacts/{external_id}",
                    headers=self._headers,
                )
        except httpx.TimeoutException as exc:
            raise CRMUnavailableError(
                "HubSpot get timed out.", provider=self.provider_name
            ) from exc
        if resp.status_code == 404:
            return None
        self._handle_response_error(resp)
        data: dict[str, Any] = resp.json()
        return CRMContactRecord(
            provider=self.provider_name,
            external_id=str(data["id"]),
            properties=dict(data.get("properties") or {}),
            is_simulated=False,
        )

    def create_contact(self, payload: CRMContactPayload) -> CRMContactRecord:
        try:
            with httpx.Client(timeout=self._timeout) as client:
                allowed_props = self._fetch_existing_custom_properties(client)
                props = _build_properties(payload, allowed_custom_properties=allowed_props)
                resp = client.post(
                    f"{self._base_url}/crm/v3/objects/contacts",
                    headers=self._headers,
                    json={"properties": props},
                )
        except httpx.TimeoutException as exc:
            raise CRMAmbiguousOutcomeError(provider=self.provider_name) from exc
        self._handle_response_error(resp, is_create=True)
        data = resp.json()
        return CRMContactRecord(
            provider=self.provider_name,
            external_id=str(data["id"]),
            properties=dict(data.get("properties") or {}),
            is_simulated=False,
        )

    def update_contact(
        self,
        external_id: str,
        payload: CRMContactPayload,
    ) -> CRMContactRecord:
        try:
            with httpx.Client(timeout=self._timeout) as client:
                allowed_props = self._fetch_existing_custom_properties(client)
                props = _build_properties(payload, allowed_custom_properties=allowed_props)
                resp = client.patch(
                    f"{self._base_url}/crm/v3/objects/contacts/{external_id}",
                    headers=self._headers,
                    json={"properties": props},
                )
        except httpx.TimeoutException as exc:
            raise CRMUnavailableError(
                "HubSpot update timed out.", provider=self.provider_name
            ) from exc
        self._handle_response_error(resp)
        data = resp.json()
        return CRMContactRecord(
            provider=self.provider_name,
            external_id=str(data["id"]),
            properties=dict(data.get("properties") or {}),
            is_simulated=False,
        )

    def sync_lead(
        self,
        payload: CRMContactPayload,
        *,
        known_external_id: str | None = None,
    ) -> CRMSyncResult:
        if known_external_id:
            rec = self.update_contact(known_external_id, payload)
            return CRMSyncResult(
                provider=self.provider_name,
                external_id=rec.external_id,
                action="updated",
                is_simulated=False,
                properties=rec.properties,
            )

        matches = self.search_contact(email=payload.email, phone_number=payload.phone_number)
        if len(matches) == 1:
            rec = self.update_contact(matches[0].external_id, payload)
            return CRMSyncResult(
                provider=self.provider_name,
                external_id=rec.external_id,
                action="reconciled",
                is_simulated=False,
                properties=rec.properties,
            )
        if len(matches) > 1:
            raise CRMConflictError(
                "Ambiguous HubSpot match: multiple contacts share phone/email; review required.",
                provider=self.provider_name,
            )

        rec = self.create_contact(payload)
        return CRMSyncResult(
            provider=self.provider_name,
            external_id=rec.external_id,
            action="created",
            is_simulated=False,
            properties=rec.properties,
        )
