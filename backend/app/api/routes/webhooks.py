"""Twilio webhook endpoints authenticated via X-Twilio-Signature (never dashboard API key)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_db_session, get_telephony_provider
from app.core.config import Settings, get_settings
from app.core.exceptions import AppError
from app.integrations.telephony.base import TelephonyProvider
from app.services.ivr_service import IvrService
from app.services.telephony_service import TelephonyService
from app.services.webhook_security import enforce_webhook_signature

router = APIRouter(prefix="/webhooks/twilio", tags=["twilio-webhooks"])


async def _parse_form_dict(request: Request) -> dict[str, str]:
    form = await request.form()
    return {str(key): str(val) for key, val in form.multi_items()}


@router.post(
    "/voice",
    summary="Inbound Twilio voice webhook returning IVR greeting TwiML",
    response_class=Response,
)
async def twilio_inbound_voice(
    request: Request,
    session: Session = Depends(get_db_session),
    provider: TelephonyProvider = Depends(get_telephony_provider),
    settings: Settings = Depends(get_settings),
) -> Response:
    params = await _parse_form_dict(request)
    enforce_webhook_signature(request=request, form_params=params, settings=settings)

    event = provider.parse_voice_event(params)
    if not event.call_sid or not event.from_number:
        raise AppError(
            "Missing required CallSid or From parameter.",
            status_code=status.HTTP_400_BAD_REQUEST,
            error_code="invalid_webhook_payload",
        )

    base = settings.public_webhook_base_url or str(request.base_url).rstrip("/")
    menu_url = f"{base}/api/v1/webhooks/twilio/voice/menu"
    outcome = IvrService(session, provider).handle_inbound_call(
        event,
        menu_action_url=menu_url,
        is_simulated=provider.is_simulated,
    )
    return Response(content=outcome.twiml_xml, media_type="application/xml")


@router.post(
    "/voice/menu",
    summary="Twilio IVR DTMF menu selection handler",
    response_class=Response,
)
async def twilio_voice_menu(
    request: Request,
    attempt: int = Query(default=1, ge=1, le=5),
    session: Session = Depends(get_db_session),
    provider: TelephonyProvider = Depends(get_telephony_provider),
    settings: Settings = Depends(get_settings),
) -> Response:
    params = await _parse_form_dict(request)
    enforce_webhook_signature(request=request, form_params=params, settings=settings)

    event = provider.parse_voice_event(params)
    if not event.call_sid:
        raise AppError(
            "Missing required CallSid parameter.",
            status_code=status.HTTP_400_BAD_REQUEST,
            error_code="invalid_webhook_payload",
        )

    base = settings.public_webhook_base_url or str(request.base_url).rstrip("/")
    menu_url = f"{base}/api/v1/webhooks/twilio/voice/menu"
    outcome = IvrService(session, provider).handle_menu_selection(
        event,
        menu_action_url=menu_url,
        attempt=attempt,
        is_simulated=provider.is_simulated,
    )
    return Response(content=outcome.twiml_xml, media_type="application/xml")


@router.post(
    "/voice/status",
    summary="Twilio call lifecycle status callback",
)
async def twilio_voice_status(
    request: Request,
    session: Session = Depends(get_db_session),
    provider: TelephonyProvider = Depends(get_telephony_provider),
    settings: Settings = Depends(get_settings),
) -> dict[str, object]:
    params = await _parse_form_dict(request)
    enforce_webhook_signature(request=request, form_params=params, settings=settings)

    event = provider.parse_voice_event(params)
    if not event.call_sid or not event.raw_status:
        raise AppError(
            "Missing required CallSid or CallStatus parameter.",
            status_code=status.HTTP_400_BAD_REQUEST,
            error_code="invalid_webhook_payload",
        )

    result = TelephonyService(session, provider, settings).process_call_status_callback(
        event,
        is_simulated=provider.is_simulated,
    )
    return {
        "acknowledged": True,
        "call_sid": result.provider_entity_id,
        "normalized_status": result.normalized_status,
        "applied": result.applied,
        "ignored_reason": result.ignored_reason,
        "is_duplicate": result.is_duplicate,
    }


@router.post(
    "/sms/inbound",
    summary="Twilio inbound SMS webhook (persists message + durable outbox job atomically)",
    response_class=Response,
)
async def twilio_inbound_sms(
    request: Request,
    session: Session = Depends(get_db_session),
    provider: TelephonyProvider = Depends(get_telephony_provider),
    settings: Settings = Depends(get_settings),
) -> Response:
    params = await _parse_form_dict(request)
    signature_valid = enforce_webhook_signature(
        request=request,
        form_params=params,
        settings=settings,
    )

    event = provider.parse_sms_event(params)
    if not event.message_sid or not event.from_number:
        raise AppError(
            "Missing required MessageSid or From parameter.",
            status_code=status.HTTP_400_BAD_REQUEST,
            error_code="invalid_webhook_payload",
        )

    result = TelephonyService(session, provider, settings).ingest_inbound_sms(
        event,
        is_simulated=provider.is_simulated,
        signature_valid=signature_valid,
    )
    return Response(content=result.ack_twiml, media_type="application/xml")


@router.post(
    "/sms/status",
    summary="Twilio SMS delivery status callback",
)
async def twilio_sms_status(
    request: Request,
    session: Session = Depends(get_db_session),
    provider: TelephonyProvider = Depends(get_telephony_provider),
    settings: Settings = Depends(get_settings),
) -> dict[str, object]:
    params = await _parse_form_dict(request)
    enforce_webhook_signature(request=request, form_params=params, settings=settings)

    event = provider.parse_sms_event(params)
    if not event.message_sid:
        raise AppError(
            "Missing required MessageSid parameter.",
            status_code=status.HTTP_400_BAD_REQUEST,
            error_code="invalid_webhook_payload",
        )

    result = TelephonyService(session, provider, settings).process_message_status_callback(
        event,
        is_simulated=provider.is_simulated,
    )
    return {
        "acknowledged": True,
        "message_sid": result.provider_entity_id,
        "normalized_status": result.normalized_status,
        "applied": result.applied,
        "ignored_reason": result.ignored_reason,
        "is_duplicate": result.is_duplicate,
    }
