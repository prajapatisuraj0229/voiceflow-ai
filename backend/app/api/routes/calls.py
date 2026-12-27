"""Voice call endpoints (listing, detail, and authorized outbound initiation)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_caller_id, get_db_session, get_telephony_provider
from app.core.config import Settings, get_settings
from app.core.exceptions import NotFoundError
from app.integrations.telephony.base import TelephonyProvider
from app.models.call import Call
from app.models.enums import CallStatus
from app.schemas.call import CallRead, OutboundCallCreate, OutboundCallResponse
from app.schemas.common import PageMeta, PaginatedResponse
from app.services.call_service import CallService
from app.services.telephony_service import TelephonyService

router = APIRouter(prefix="/calls", tags=["calls"])


@router.get(
    "",
    response_model=PaginatedResponse[CallRead],
    summary="List calls",
)
def list_calls(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    lead_id: uuid.UUID | None = Query(default=None),
    status_filter: CallStatus | None = Query(default=None, alias="status"),
    session: Session = Depends(get_db_session),
) -> PaginatedResponse[CallRead]:
    items, total = CallService(session).list_calls(
        limit=limit,
        offset=offset,
        lead_id=lead_id,
        status=status_filter,
    )
    return PaginatedResponse(
        items=[CallRead.model_validate(item) for item in items],
        meta=PageMeta(
            total=total,
            limit=limit,
            offset=offset,
            has_more=(offset + len(items)) < total,
        ),
    )


@router.get(
    "/{call_id}",
    response_model=CallRead,
    summary="Get a call by ID",
)
def get_call(
    call_id: uuid.UUID,
    session: Session = Depends(get_db_session),
) -> CallRead:
    call = session.get(Call, call_id)
    if call is None:
        raise NotFoundError(f"Call {call_id} was not found.")
    return CallRead.model_validate(call)


@router.post(
    "/outbound",
    response_model=OutboundCallResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Initiate an authorized outbound call",
)
def initiate_outbound_call(
    payload: OutboundCallCreate,
    session: Session = Depends(get_db_session),
    provider: TelephonyProvider = Depends(get_telephony_provider),
    settings: Settings = Depends(get_settings),
    caller_id: str = Depends(get_caller_id),
) -> OutboundCallResponse:
    service = TelephonyService(session, provider, settings)
    result = service.initiate_outbound_call(
        lead_id=payload.lead_id,
        purpose=payload.purpose,
        caller_id=caller_id,
        idempotency_key=payload.idempotency_key,
    )
    return OutboundCallResponse(
        call=CallRead.model_validate(result.call),
        replayed_from_idempotency=result.replayed_from_idempotency,
    )
