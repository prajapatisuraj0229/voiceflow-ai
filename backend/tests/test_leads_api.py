"""Integration tests for Lead, Call, and Conversation API endpoints."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.main import create_app
from app.models import (
    Call,
    CallDirection,
    CallStatus,
    Conversation,
    ConversationChannel,
    ConversationStatus,
    InsuranceCategory,
    Lead,
)


def test_create_get_and_update_lead(client: TestClient) -> None:
    create_payload = {
        "full_name": "Alex Rivera",
        "phone_number": "+1 (415) 555-0199",
        "email": "alex.rivera@example.com",
        "insurance_category": "auto",
        "outreach_consent": True,
        "consent_source": "web_form",
        "timezone": "America/Los_Angeles",
    }
    created_resp = client.post("/api/v1/leads", json=create_payload)
    assert created_resp.status_code == 201
    created = created_resp.json()
    lead_id = created["id"]
    assert created["phone_number"] == "+14155550199"
    assert created["outreach_consent"] is True
    assert created["consent_recorded_at"] is not None
    assert created["opted_out"] is False

    get_resp = client.get(f"/api/v1/leads/{lead_id}")
    assert get_resp.status_code == 200
    assert get_resp.json()["email"] == "alex.rivera@example.com"

    patch_resp = client.patch(
        f"/api/v1/leads/{lead_id}",
        json={"lead_status": "qualified", "opted_out": True},
    )
    assert patch_resp.status_code == 200
    updated = patch_resp.json()
    assert updated["lead_status"] == "qualified"
    assert updated["opted_out"] is True
    assert updated["opted_out_at"] is not None


def test_duplicate_lead_phone_returns_409_conflict(client: TestClient) -> None:
    payload = {
        "full_name": "First Lead",
        "phone_number": "+14155550150",
        "insurance_category": "home",
    }
    assert client.post("/api/v1/leads", json=payload).status_code == 201

    dup_resp = client.post("/api/v1/leads", json={**payload, "full_name": "Second Lead"})
    assert dup_resp.status_code == 409
    assert dup_resp.json()["error"]["code"] == "conflict"


def test_invalid_lead_payload_returns_422_error_envelope(client: TestClient) -> None:
    bad_payload = {
        "full_name": "   ",
        "phone_number": "not-a-phone",
        "email": "invalid-email",
        "insurance_category": "auto",
        "timezone": "Mars/Olympus_Mons",
    }
    resp = client.post("/api/v1/leads", json=bad_payload)
    assert resp.status_code == 422
    body = resp.json()
    assert body["error"]["code"] == "validation_error"
    assert len(body["error"]["details"]) >= 3


def test_get_nonexistent_lead_returns_404(client: TestClient) -> None:
    resp = client.get(f"/api/v1/leads/{uuid.uuid4()}")
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "not_found"


def test_leads_pagination_and_filtering(client: TestClient) -> None:
    for idx in range(5):
        category = "auto" if idx < 3 else "life"
        resp = client.post(
            "/api/v1/leads",
            json={
                "full_name": f"Lead {idx}",
                "phone_number": f"+1415555012{idx}",
                "insurance_category": category,
            },
        )
        assert resp.status_code == 201

    page_1 = client.get("/api/v1/leads?limit=2&offset=0").json()
    assert len(page_1["items"]) == 2
    assert page_1["meta"] == {"total": 5, "limit": 2, "offset": 0, "has_more": True}

    page_3 = client.get("/api/v1/leads?limit=2&offset=4").json()
    assert len(page_3["items"]) == 1
    assert page_3["meta"]["has_more"] is False

    filtered = client.get("/api/v1/leads?insurance_category=life").json()
    assert filtered["meta"]["total"] == 2


def test_list_calls_and_conversations(client: TestClient, db_session: Session) -> None:
    lead = Lead(
        full_name="Sam Carter",
        phone_number="+13125550188",
        insurance_category=InsuranceCategory.HOME,
    )
    db_session.add(lead)
    db_session.flush()

    now = datetime.now(UTC)
    db_session.add(
        Call(
            lead_id=lead.id,
            provider="synthetic_demo",
            provider_call_id="call-test-001",
            direction=CallDirection.INBOUND,
            status=CallStatus.COMPLETED,
            duration_seconds=120,
            started_at=now,
            completed_at=now,
        )
    )
    db_session.add(
        Conversation(
            lead_id=lead.id,
            channel=ConversationChannel.SMS,
            status=ConversationStatus.ACTIVE,
        )
    )
    db_session.commit()

    calls_resp = client.get(f"/api/v1/calls?lead_id={lead.id}")
    assert calls_resp.status_code == 200
    assert calls_resp.json()["meta"]["total"] == 1
    assert calls_resp.json()["items"][0]["provider_call_id"] == "call-test-001"

    conv_resp = client.get(f"/api/v1/conversations?lead_id={lead.id}&channel=sms")
    assert conv_resp.status_code == 200
    assert conv_resp.json()["meta"]["total"] == 1


def test_api_key_auth_enforced_when_configured(pg_engine, db_session) -> None:
    _ = db_session
    settings = Settings(
        _env_file=None,
        app_env="test",
        database_url=str(pg_engine.url),
        app_api_key="test-secret-key-123456",
    )
    app = create_app(settings=settings, db_engine=pg_engine)
    with TestClient(app) as authed_client:
        assert authed_client.get("/health").status_code == 200
        assert authed_client.get("/api/v1/leads").status_code == 401
        assert (
            authed_client.get(
                "/api/v1/leads",
                headers={"X-API-Key": "wrong-key"},
            ).status_code
            == 401
        )
        assert (
            authed_client.get(
                "/api/v1/leads",
                headers={"X-API-Key": "test-secret-key-123456"},
            ).status_code
            == 200
        )
