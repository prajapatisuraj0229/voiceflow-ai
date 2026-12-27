"""Authenticated demo simulation endpoints reusing core production services.

Explicitly disabled in production unless DEMO_ENDPOINTS_ENABLED=true and authenticated.
Never touches Twilio API or sends real calls/SMS.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_db_session
from app.core.config import Settings, get_settings
from app.core.exceptions import AppError
from app.integrations.telephony.mock_provider import MockTelephonyProvider
from app.schemas.demo import (
    DemoCallStatusRequest,
    DemoInboundCallRequest,
    DemoInboundSmsRequest,
    DemoMessageStatusRequest,
)
from app.services.ivr_service import IvrService
from app.services.telephony_service import TelephonyService

router = APIRouter(prefix="/demo", tags=["demo-simulation"])


def _ensure_demo_enabled(settings: Settings = Depends(get_settings)) -> None:
    if settings.app_env == "production" and not settings.demo_endpoints_enabled:
        raise AppError(
            "Demo simulation endpoints are disabled in production.",
            status_code=status.HTTP_403_FORBIDDEN,
            error_code="demo_disabled",
        )
    if not settings.demo_mode and settings.app_env == "production":
        raise AppError(
            "Demo simulation endpoints are disabled in live production mode.",
            status_code=status.HTTP_403_FORBIDDEN,
            error_code="demo_disabled",
        )


@router.post(
    "/inbound-sms",
    summary="Simulate an inbound SMS webhook through the real ingestion pipeline",
    dependencies=[Depends(_ensure_demo_enabled)],
)
def demo_inbound_sms(
    payload: DemoInboundSmsRequest,
    session: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> dict[str, object]:
    provider = MockTelephonyProvider()
    event = provider.parse_sms_event(
        {
            "MessageSid": payload.message_sid,
            "From": payload.from_number,
            "To": payload.to_number,
            "Body": payload.body,
        }
    )
    result = TelephonyService(session, provider, settings).ingest_inbound_sms(
        event,
        is_simulated=True,
        signature_valid=None,
    )
    return {
        "simulated": True,
        "webhook_event_id": str(result.webhook_event_id),
        "is_duplicate": result.is_duplicate,
        "message_id": str(result.message_id) if result.message_id else None,
        "job_id": str(result.job_id) if result.job_id else None,
        "opted_out_triggered": result.opted_out_triggered,
    }


@router.post(
    "/inbound-call",
    summary="Simulate an inbound voice call or IVR menu selection",
    dependencies=[Depends(_ensure_demo_enabled)],
)
def demo_inbound_call(
    payload: DemoInboundCallRequest,
    session: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> dict[str, object]:
    provider = MockTelephonyProvider()
    event = provider.parse_voice_event(
        {
            "CallSid": payload.call_sid,
            "From": payload.from_number,
            "To": payload.to_number,
            "CallStatus": payload.call_status,
            **({"Digits": payload.digits} if payload.digits is not None else {}),
        }
    )
    base = settings.public_webhook_base_url or "http://localhost:8000"
    menu_url = f"{base}/api/v1/webhooks/twilio/voice/menu"
    ivr = IvrService(session, provider)
    if payload.digits is not None:
        outcome = ivr.handle_menu_selection(
            event,
            menu_action_url=menu_url,
            attempt=payload.attempt,
            is_simulated=True,
        )
    else:
        outcome = ivr.handle_inbound_call(
            event,
            menu_action_url=menu_url,
            is_simulated=True,
        )
    return {
        "simulated": True,
        "call_id": str(outcome.call.id),
        "lead_id": str(outcome.lead.id),
        "is_duplicate_call": outcome.is_duplicate_call,
        "selected_action": outcome.selected_action,
        "callback_request_id": (
            str(outcome.callback_request.id) if outcome.callback_request else None
        ),
        "twiml_xml": outcome.twiml_xml,
    }


@router.post(
    "/call-status",
    summary="Simulate a call status callback",
    dependencies=[Depends(_ensure_demo_enabled)],
)
def demo_call_status(
    payload: DemoCallStatusRequest,
    session: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> dict[str, object]:
    provider = MockTelephonyProvider()
    form: dict[str, str] = {
        "CallSid": payload.call_sid,
        "CallStatus": payload.call_status,
    }
    if payload.duration_seconds is not None:
        form["CallDuration"] = str(payload.duration_seconds)
    if payload.timestamp:
        form["Timestamp"] = payload.timestamp
    event = provider.parse_voice_event(form)
    result = TelephonyService(session, provider, settings).process_call_status_callback(
        event,
        is_simulated=True,
    )
    return {
        "simulated": True,
        "call_sid": result.provider_entity_id,
        "normalized_status": result.normalized_status,
        "applied": result.applied,
        "ignored_reason": result.ignored_reason,
        "is_duplicate": result.is_duplicate,
    }


@router.post(
    "/message-status",
    summary="Simulate an SMS delivery status callback",
    dependencies=[Depends(_ensure_demo_enabled)],
)
def demo_message_status(
    payload: DemoMessageStatusRequest,
    session: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> dict[str, object]:
    provider = MockTelephonyProvider()
    form: dict[str, str] = {
        "MessageSid": payload.message_sid,
        "MessageStatus": payload.message_status,
    }
    if payload.error_code:
        form["ErrorCode"] = payload.error_code
    if payload.error_message:
        form["ErrorMessage"] = payload.error_message
    event = provider.parse_sms_event(form)
    result = TelephonyService(session, provider, settings).process_message_status_callback(
        event,
        is_simulated=True,
    )
    return {
        "simulated": True,
        "message_sid": result.provider_entity_id,
        "normalized_status": result.normalized_status,
        "applied": result.applied,
        "ignored_reason": result.ignored_reason,
        "is_duplicate": result.is_duplicate,
    }
