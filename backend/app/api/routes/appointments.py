"""Callback scheduling & appointment management endpoints."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any

from fastapi import APIRouter, Depends, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.dependencies import get_db_session
from app.core.config import Settings, get_settings
from app.core.exceptions import NotFoundError
from app.models import Appointment
from app.models.enums import AppointmentStatus
from app.schemas.common import PageMeta, PaginatedResponse
from app.services.scheduling_service import SchedulingService

router = APIRouter(prefix="/appointments", tags=["appointments"])


class AppointmentCreate(BaseModel):
    lead_id: uuid.UUID
    start_at: datetime
    timezone: str = Field(default="UTC", max_length=64)
    duration_minutes: int = Field(default=30, ge=15, le=120)
    resource_id: str = Field(default="default-agent", max_length=100)
    callback_request_id: uuid.UUID | None = None
    notes: str | None = Field(default=None, max_length=500)


class AppointmentReschedule(BaseModel):
    new_start_at: datetime
    duration_minutes: int = Field(default=30, ge=15, le=120)


class AppointmentCancel(BaseModel):
    reason: str | None = Field(default=None, max_length=300)


def _serialize_appt(a: Appointment) -> dict[str, Any]:
    return {
        "id": str(a.id),
        "lead_id": str(a.lead_id),
        "callback_request_id": str(a.callback_request_id) if a.callback_request_id else None,
        "resource_id": a.resource_id,
        "scheduled_at": a.scheduled_at.isoformat(),
        "end_at": a.end_at.isoformat() if a.end_at else None,
        "timezone": a.timezone,
        "agency_timezone": a.agency_timezone,
        "external_calendar_id": a.external_calendar_id,
        "status": a.status.value,
        "notes": a.notes,
        "created_at": a.created_at.isoformat(),
        "updated_at": a.updated_at.isoformat(),
    }


@router.get("/availability", summary="List available callback slots (IANA TZ & DST aware)")
def get_availability(
    target_date: date = Query(..., alias="date"),
    customer_timezone: str = Query(default="UTC"),
    resource_id: str = Query(default="default-agent"),
    duration_minutes: int = Query(default=30, ge=15, le=120),
    session: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    svc = SchedulingService(session, agency_timezone=settings.default_agency_timezone)
    slots = svc.list_available_slots(
        target_date=target_date,
        customer_timezone=customer_timezone,
        resource_id=resource_id,
        duration_minutes=duration_minutes,
    )
    return {
        "date": target_date.isoformat(),
        "agency_timezone": settings.default_agency_timezone,
        "customer_timezone": customer_timezone,
        "slots": [
            {
                "start_at_utc": s.start_at_utc.isoformat(),
                "end_at_utc": s.end_at_utc.isoformat(),
                "display_start_local": s.display_start_local,
                "display_start_customer": s.display_start_customer,
                "resource_id": s.resource_id,
            }
            for s in slots
        ],
    }


@router.post("", status_code=status.HTTP_201_CREATED, summary="Book a confirmed appointment")
def create_appointment(
    payload: AppointmentCreate,
    session: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    svc = SchedulingService(session, agency_timezone=settings.default_agency_timezone)
    appt = svc.book_appointment(
        lead_id=payload.lead_id,
        start_at=payload.start_at,
        customer_timezone=payload.timezone,
        duration_minutes=payload.duration_minutes,
        resource_id=payload.resource_id,
        callback_request_id=payload.callback_request_id,
        notes=payload.notes,
    )
    return _serialize_appt(appt)


@router.get("", summary="List appointments")
def list_appointments(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    lead_id: uuid.UUID | None = Query(default=None),
    status_filter: AppointmentStatus | None = Query(default=None, alias="status"),
    session: Session = Depends(get_db_session),
) -> PaginatedResponse[dict[str, Any]]:
    filters = []
    if lead_id is not None:
        filters.append(Appointment.lead_id == lead_id)
    if status_filter is not None:
        filters.append(Appointment.status == status_filter)
    count_stmt = select(func.count(Appointment.id))
    items_stmt = select(Appointment).order_by(Appointment.scheduled_at.asc())
    if filters:
        count_stmt = count_stmt.where(*filters)
        items_stmt = items_stmt.where(*filters)
    total = session.execute(count_stmt).scalar_one()
    items = list(session.execute(items_stmt.limit(limit).offset(offset)).scalars().all())
    return PaginatedResponse(
        items=[_serialize_appt(a) for a in items],
        meta=PageMeta(
            total=total, limit=limit, offset=offset, has_more=(offset + len(items)) < total
        ),
    )


@router.get("/{appointment_id}", summary="Get appointment by ID")
def get_appointment(
    appointment_id: uuid.UUID,
    session: Session = Depends(get_db_session),
) -> dict[str, Any]:
    appt = session.get(Appointment, appointment_id)
    if appt is None:
        raise NotFoundError(f"Appointment {appointment_id} was not found.")
    return _serialize_appt(appt)


@router.post("/{appointment_id}/reschedule", summary="Reschedule an appointment")
def reschedule_appointment(
    appointment_id: uuid.UUID,
    payload: AppointmentReschedule,
    session: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    svc = SchedulingService(session, agency_timezone=settings.default_agency_timezone)
    appt = svc.reschedule_appointment(
        appointment_id,
        new_start_at=payload.new_start_at,
        duration_minutes=payload.duration_minutes,
    )
    return _serialize_appt(appt)


@router.post("/{appointment_id}/cancel", summary="Cancel an appointment")
def cancel_appointment(
    appointment_id: uuid.UUID,
    payload: AppointmentCancel,
    session: Session = Depends(get_db_session),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    svc = SchedulingService(session, agency_timezone=settings.default_agency_timezone)
    appt = svc.cancel_appointment(appointment_id, reason=payload.reason)
    return _serialize_appt(appt)
