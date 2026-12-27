"""CRM provider factory selecting Mock or HubSpot explicitly."""

from __future__ import annotations

from app.core.config import Settings
from app.integrations.crm.base import CRMProvider
from app.integrations.crm.exceptions import CRMAuthError
from app.integrations.crm.hubspot_provider import HubSpotCRMProvider
from app.integrations.crm.mock_provider import MockCRMProvider


def build_crm_provider(settings: Settings) -> CRMProvider:
    if settings.crm_provider_name == "mock":
        return MockCRMProvider()
    if settings.crm_provider_name == "hubspot":
        token = (
            settings.hubspot_access_token.get_secret_value()
            if settings.hubspot_access_token is not None
            else ""
        )
        return HubSpotCRMProvider(
            access_token=token,
            base_url=settings.hubspot_base_url,
        )
    raise CRMAuthError(
        f"Unsupported CRM_PROVIDER: {settings.crm_provider_name!r}",
        provider=settings.crm_provider_name,
    )
