"""Abstract CRM provider interface."""

from __future__ import annotations

from abc import ABC, abstractmethod

from app.integrations.crm.schemas import CRMContactPayload, CRMContactRecord, CRMSyncResult


class CRMProvider(ABC):
    provider_name: str
    is_simulated: bool

    @abstractmethod
    def search_contact(
        self,
        *,
        email: str | None = None,
        phone_number: str | None = None,
    ) -> list[CRMContactRecord]: ...

    @abstractmethod
    def get_contact(self, external_id: str) -> CRMContactRecord | None: ...

    @abstractmethod
    def create_contact(self, payload: CRMContactPayload) -> CRMContactRecord: ...

    @abstractmethod
    def update_contact(
        self,
        external_id: str,
        payload: CRMContactPayload,
    ) -> CRMContactRecord: ...

    @abstractmethod
    def sync_lead(
        self,
        payload: CRMContactPayload,
        *,
        known_external_id: str | None = None,
    ) -> CRMSyncResult: ...
