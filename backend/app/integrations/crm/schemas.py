"""Provider-agnostic CRM contact dataclasses."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class CRMContactPayload:
    lead_id: str
    first_name: str
    last_name: str
    phone_number: str
    email: str | None = None
    insurance_category: str | None = None
    lead_status: str | None = None
    custom_properties: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class CRMContactRecord:
    provider: str
    external_id: str
    properties: dict[str, Any]
    is_simulated: bool


@dataclass(frozen=True)
class CRMSyncResult:
    provider: str
    external_id: str
    action: str  # "created" | "updated" | "reconciled"
    is_simulated: bool
    properties: dict[str, Any] = field(default_factory=dict)
