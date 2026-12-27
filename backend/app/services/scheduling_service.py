"""Local PostgreSQL-backed callback scheduling service (IANA timezone & DST safe)."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from fastapi import status
from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError, ConflictError, NotFoundError
from app.integrations.calendar.schemas import TimeSlot
from app.models import Appointment, AppointmentStatus, Lead
from app.services.activity_service import record_lead_activity
from app.utils.datetime_utils import ensure_utc, utc_now, validate_timezone_name

DEFAULT_START_HOUR = 9
DEFAULT_END_HOUR = 17
DEFAULT_SLOT_MINUTES = 30


class SchedulingService:
    """Manages timezone-aware availability, booking, rescheduling, and cancellation."""

    def __init__(self, session: Session, *, agency_timezone: str = "America/New_York") -> None:
        self.session = session
        self.agency_timezone = validate_timezone_name(agency_timezone)

    def _has_overlap(
        self,
        *,
        resource_id: str,
        start_utc: datetime,
        end_utc: datetime,
        exclude_appointment_id: uuid.UUID | None = None,
    ) -> bool:
        conditions = [
            Appointment.resource_id == resource_id,
            Appointment.status.in_([AppointmentStatus.REQUESTED, AppointmentStatus.CONFIRMED]),
            Appointment.scheduled_at < end_utc,
            Appointment.end_at > start_utc,
        ]
        if exclude_appointment_id is not None:
            conditions.append(Appointment.id != exclude_appointment_id)
        existing = self.session.execute(
            select(Appointment.id).where(and_(*conditions)).limit(1).with_for_update()
        ).scalar_one_or_none()
        return existing is not None

    def list_available_slots(
        self,
        *,
        target_date: date,
        customer_timezone: str = "UTC",
        resource_id: str = "default-agent",
        duration_minutes: int = DEFAULT_SLOT_MINUTES,
    ) -> list[TimeSlot]:
        cust_tz = ZoneInfo(validate_timezone_name(customer_timezone))
        agency_tz = ZoneInfo(self.agency_timezone)

        day_start_local = datetime.combine(
            target_date, time(DEFAULT_START_HOUR, 0), tzinfo=agency_tz
        )
        day_end_local = datetime.combine(target_date, time(DEFAULT_END_HOUR, 0), tzinfo=agency_tz)

        # Load existing appointments overlapping this day in UTC.
        booked_rows = list(
            self.session.execute(
                select(Appointment).where(
                    Appointment.resource_id == resource_id,
                    Appointment.status.in_(
                        [AppointmentStatus.REQUESTED, AppointmentStatus.CONFIRMED]
                    ),
                    Appointment.scheduled_at < day_end_local.astimezone(UTC),
                    Appointment.end_at > day_start_local.astimezone(UTC),
                )
            )
            .scalars()
            .all()
        )

        slots: list[TimeSlot] = []
        cursor_local = day_start_local
        step = timedelta(minutes=duration_minutes)
        while cursor_local + step <= day_end_local:
            slot_start_utc = cursor_local.astimezone(UTC)
            slot_end_utc = (cursor_local + step).astimezone(UTC)
            overlaps = any(
                row.scheduled_at < slot_end_utc
                and (row.end_at or row.scheduled_at + step) > slot_start_utc
                for row in booked_rows
            )
            if not overlaps:
                slots.append(
                    TimeSlot(
                        start_at_utc=slot_start_utc,
                        end_at_utc=slot_end_utc,
                        resource_id=resource_id,
                        agency_timezone=self.agency_timezone,
                        display_start_local=cursor_local.isoformat(),
                        display_start_customer=slot_start_utc.astimezone(cust_tz).isoformat(),
                        customer_timezone=customer_timezone,
                    )
                )
            cursor_local = cursor_local + step
        return slots

    def book_appointment(
        self,
        *,
        lead_id: uuid.UUID,
        start_at: datetime,
        customer_timezone: str,
        duration_minutes: int = DEFAULT_SLOT_MINUTES,
        resource_id: str = "default-agent",
        callback_request_id: uuid.UUID | None = None,
        notes: str | None = None,
    ) -> Appointment:
        lead = self.session.get(Lead, lead_id)
        if lead is None:
            raise NotFoundError(f"Lead {lead_id} was not found.")
        if lead.opted_out:
            raise AppError(
                "Cannot book an appointment for an opted-out lead.",
                status_code=status.HTTP_403_FORBIDDEN,
                error_code="lead_opted_out",
            )

        validate_timezone_name(customer_timezone)
        start_utc = ensure_utc(start_at)
        if start_utc <= utc_now():
            raise AppError(
                "Appointment start time must be in the future.",
                status_code=status.HTTP_400_BAD_REQUEST,
                error_code="past_appointment_forbidden",
            )
        end_utc = start_utc + timedelta(minutes=duration_minutes)

        # Final availability validation inside transaction with row locking.
        if self._has_overlap(resource_id=resource_id, start_utc=start_utc, end_utc=end_utc):
            raise ConflictError(
                "Requested slot overlaps an existing appointment for this resource."
            )

        appointment = Appointment(
            lead_id=lead.id,
            callback_request_id=callback_request_id,
            resource_id=resource_id,
            scheduled_at=start_utc,
            end_at=end_utc,
            timezone=customer_timezone,
            agency_timezone=self.agency_timezone,
            status=AppointmentStatus.CONFIRMED,
            notes=notes,
        )
        self.session.add(appointment)
        self.session.flush()
        record_lead_activity(
            self.session,
            lead_id=lead.id,
            event_type="AppointmentConfirmed",
            source="local_scheduler",
            operation_id=str(appointment.id),
            description=f"Appointment confirmed for {start_utc.isoformat()} ({customer_timezone}).",
            metadata={"resource_id": resource_id},
        )
        self.session.commit()
        self.session.refresh(appointment)
        return appointment

    def reschedule_appointment(
        self,
        appointment_id: uuid.UUID,
        *,
        new_start_at: datetime,
        duration_minutes: int = DEFAULT_SLOT_MINUTES,
    ) -> Appointment:
        appointment = self.session.get(Appointment, appointment_id)
        if appointment is None:
            raise NotFoundError(f"Appointment {appointment_id} was not found.")
        if appointment.status == AppointmentStatus.CANCELED:
            raise ConflictError("Cannot reschedule a canceled appointment.")

        start_utc = ensure_utc(new_start_at)
        if start_utc <= utc_now():
            raise AppError(
                "Rescheduled appointment start time must be in the future.",
                status_code=status.HTTP_400_BAD_REQUEST,
                error_code="past_appointment_forbidden",
            )
        end_utc = start_utc + timedelta(minutes=duration_minutes)
        if self._has_overlap(
            resource_id=appointment.resource_id,
            start_utc=start_utc,
            end_utc=end_utc,
            exclude_appointment_id=appointment.id,
        ):
            raise ConflictError("New slot overlaps an existing appointment.")

        appointment.scheduled_at = start_utc
        appointment.end_at = end_utc
        appointment.status = AppointmentStatus.CONFIRMED
        record_lead_activity(
            self.session,
            lead_id=appointment.lead_id,
            event_type="AppointmentRescheduled",
            source="local_scheduler",
            operation_id=str(appointment.id),
            description=f"Appointment rescheduled to {start_utc.isoformat()}.",
        )
        self.session.commit()
        self.session.refresh(appointment)
        return appointment

    def cancel_appointment(
        self,
        appointment_id: uuid.UUID,
        *,
        reason: str | None = None,
    ) -> Appointment:
        appointment = self.session.get(Appointment, appointment_id)
        if appointment is None:
            raise NotFoundError(f"Appointment {appointment_id} was not found.")
        appointment.status = AppointmentStatus.CANCELED
        if reason:
            appointment.notes = reason
        record_lead_activity(
            self.session,
            lead_id=appointment.lead_id,
            event_type="AppointmentCanceled",
            source="local_scheduler",
            operation_id=str(appointment.id),
            description="Appointment canceled.",
            metadata={"reason": reason or ""},
        )
        self.session.commit()
        self.session.refresh(appointment)
        return appointment
