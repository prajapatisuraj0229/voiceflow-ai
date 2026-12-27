"""Phase 6 security & reliability regression tests (offline unit tests)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock

import pytest

from app.core.exceptions import AppError
from app.models import InsuranceCategory, Lead
from app.schemas.lead import LeadUpdate
from app.services.lead_service import LeadService
from app.services.scheduling_service import SchedulingService


def test_update_lead_blocks_clearing_opt_out() -> None:
    """BUG-02 regression: ordinary PATCH cannot clear opted_out=True."""
    lead = Lead(
        id=uuid.uuid4(),
        full_name="Opted Out Lead",
        phone_number="+14155550199",
        insurance_category=InsuranceCategory.AUTO,
        outreach_consent=True,
        opted_out=True,
        opted_out_at=datetime.now(UTC),
    )
    mock_session = MagicMock()
    service = LeadService(mock_session)
    service.repository.get_by_id = MagicMock(return_value=lead)

    with pytest.raises(AppError, match="Cannot clear an existing opt-out") as exc_info:
        service.update_lead(lead.id, LeadUpdate(opted_out=False))
    assert exc_info.value.error_code == "opt_out_immutable"
    mock_session.commit.assert_not_called()


def test_book_appointment_rejects_past_timestamp() -> None:
    """BUG-01 regression: past appointment booking must fail with HTTP 400."""
    lead = Lead(
        id=uuid.uuid4(),
        full_name="Future Only",
        phone_number="+14155550198",
        insurance_category=InsuranceCategory.AUTO,
        outreach_consent=True,
        opted_out=False,
    )
    mock_session = MagicMock()
    mock_session.get.return_value = lead
    svc = SchedulingService(mock_session, agency_timezone="America/New_York")

    past_time = datetime.now(UTC) - timedelta(hours=2)
    with pytest.raises(AppError, match="must be in the future") as exc_info:
        svc.book_appointment(
            lead_id=lead.id,
            start_at=past_time,
            customer_timezone="America/New_York",
        )
    assert exc_info.value.error_code == "past_appointment_forbidden"
    mock_session.commit.assert_not_called()


def test_reschedule_appointment_rejects_past_timestamp() -> None:
    """BUG-01 regression: rescheduling into the past must fail with HTTP 400."""
    from app.models import Appointment, AppointmentStatus

    appt = Appointment(
        id=uuid.uuid4(),
        lead_id=uuid.uuid4(),
        resource_id="default-agent",
        scheduled_at=datetime.now(UTC) + timedelta(days=2),
        end_at=datetime.now(UTC) + timedelta(days=2, minutes=30),
        timezone="America/New_York",
        agency_timezone="America/New_York",
        status=AppointmentStatus.CONFIRMED,
    )
    mock_session = MagicMock()
    mock_session.get.return_value = appt
    svc = SchedulingService(mock_session, agency_timezone="America/New_York")

    with pytest.raises(AppError, match="must be in the future") as exc_info:
        svc.reschedule_appointment(appt.id, new_start_at=datetime.now(UTC) - timedelta(minutes=30))
    assert exc_info.value.error_code == "past_appointment_forbidden"
    mock_session.commit.assert_not_called()


def test_database_operational_error_returns_503_not_500() -> None:
    """BUG-03 regression: unreachable PostgreSQL must return HTTP 503 database_unavailable."""
    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine

    from app.core.config import Settings
    from app.main import create_app

    unreachable = create_engine(
        "postgresql+psycopg://postgres:postgres@127.0.0.1:1/nonexistent",
        connect_args={"connect_timeout": 1},
    )
    settings = Settings(
        _env_file=None,
        app_env="test",
        database_url="postgresql+psycopg://postgres:postgres@127.0.0.1:1/nonexistent",
    )
    app = create_app(settings=settings, db_engine=unreachable)
    try:
        with TestClient(app) as client:
            resp = client.get("/api/v1/leads")
            assert resp.status_code == 503
            body = resp.json()
            assert body["error"]["code"] == "database_unavailable"
            assert "PostgreSQL" in body["error"]["message"]
            assert "postgres:postgres" not in str(body)
    finally:
        unreachable.dispose()
