"""CRM integration package."""

from app.integrations.crm.base import CRMProvider
from app.integrations.crm.factory import build_crm_provider
from app.integrations.crm.hubspot_provider import HubSpotCRMProvider
from app.integrations.crm.mock_provider import MockCRMProvider

__all__ = ["CRMProvider", "HubSpotCRMProvider", "MockCRMProvider", "build_crm_provider"]
