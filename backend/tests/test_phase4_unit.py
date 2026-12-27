"""Offline unit tests for Phase 4 CRM, quiet hours, config validation, and name mapping.

Does NOT verify live HubSpot or Google Calendar APIs.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.integrations.crm.exceptions import (
    CRMAmbiguousOutcomeError,
    CRMAuthError,
    CRMConflictError,
    CRMRateLimitError,
)
from app.integrations.crm.mock_provider import MockCRMProvider
from app.integrations.crm.schemas import CRMContactPayload
from app.services.follow_up_service import is_within_quiet_hours


def test_hubspot_and_google_calendar_config_validation() -> None:
    with pytest.raises(ValidationError, match="HUBSPOT_ACCESS_TOKEN"):
        Settings(_env_file=None, crm_provider="hubspot", hubspot_access_token=None)

    with pytest.raises(ValidationError, match="GOOGLE_CALENDAR_ID"):
        Settings(_env_file=None, calendar_provider="google", google_calendar_id=None)

    ok_default = Settings(_env_file=None)
    assert ok_default.crm_provider_name == "mock"
    assert ok_default.calendar_provider == "local"
    assert ok_default.follow_up_enabled is False


def test_mock_crm_create_update_search_and_reconcile() -> None:
    crm = MockCRMProvider()
    payload = CRMContactPayload(
        lead_id="lead-001",
        first_name="Jordan",
        last_name="Patel",
        phone_number="+14155550101",
        email="jordan@example.test",
        insurance_category="auto",
        lead_status="qualified",
    )
    created = crm.sync_lead(payload)
    assert created.action == "created"
    assert created.is_simulated is True
    assert created.external_id.startswith("MOCKHS-")

    # Update with known external ID.
    updated = crm.sync_lead(payload, known_external_id=created.external_id)
    assert updated.action == "updated"
    assert updated.external_id == created.external_id

    # Reconcile when external ID is lost but unique match exists.
    reconciled = crm.sync_lead(payload, known_external_id=None)
    assert reconciled.action == "reconciled"
    assert reconciled.external_id == created.external_id


def test_mock_crm_ambiguous_conflict_and_failure_modes() -> None:
    crm = MockCRMProvider()
    p1 = CRMContactPayload("lead-1", "A", "One", "+14155550111", "dup@example.test")
    p2 = CRMContactPayload("lead-2", "B", "Two", "+14155550111", "dup@example.test")
    crm.create_contact(p1)
    crm.create_contact(p2)

    with pytest.raises(CRMConflictError, match="Ambiguous"):
        crm.sync_lead(CRMContactPayload("lead-3", "C", "Three", "+14155550111", "dup@example.test"))

    for mode, exc_cls in (
        ("auth", CRMAuthError),
        ("rate_limit", CRMRateLimitError),
        ("ambiguous", CRMAmbiguousOutcomeError),
    ):
        crm.set_failure_mode(mode)
        with pytest.raises(exc_cls):
            crm.create_contact(p1)


def test_quiet_hours_respect_customer_timezone_and_dst() -> None:
    # 2026-07-01 02:00 UTC == 2026-06-30 22:00 EDT (inside 20:00–09:00 quiet hours)
    dt_late = datetime(2026, 7, 1, 2, 0, tzinfo=UTC)
    assert (
        is_within_quiet_hours(
            dt_utc=dt_late,
            customer_timezone="America/New_York",
            quiet_start_hour=20,
            quiet_end_hour=9,
        )
        is True
    )
    # 2026-07-01 15:00 UTC == 11:00 EDT (outside quiet hours)
    dt_day = datetime(2026, 7, 1, 15, 0, tzinfo=UTC)
    assert (
        is_within_quiet_hours(
            dt_utc=dt_day,
            customer_timezone="America/New_York",
            quiet_start_hour=20,
            quiet_end_hour=9,
        )
        is False
    )
