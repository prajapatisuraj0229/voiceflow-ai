"""Business logic for managing insurance leads."""

from __future__ import annotations

import uuid

from fastapi import status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import AppError, ConflictError, NotFoundError
from app.models.enums import InsuranceCategory, LeadStatus
from app.models.lead import Lead
from app.repositories.lead_repository import LeadRepository
from app.schemas.lead import LeadCreate, LeadUpdate
from app.utils.datetime_utils import ensure_utc, utc_now


class LeadService:
    """Coordinates lead validation, consent timestamp invariants, and persistence."""

    def __init__(self, session: Session) -> None:
        self.session = session
        self.repository = LeadRepository(session)

    def list_leads(
        self,
        *,
        limit: int,
        offset: int,
        lead_status: LeadStatus | None = None,
        insurance_category: InsuranceCategory | None = None,
    ) -> tuple[list[Lead], int]:
        return self.repository.list(
            limit=limit,
            offset=offset,
            lead_status=lead_status,
            insurance_category=insurance_category,
        )

    def get_lead(self, lead_id: uuid.UUID) -> Lead:
        lead = self.repository.get_by_id(lead_id)
        if lead is None:
            raise NotFoundError(f"Lead {lead_id} was not found.")
        return lead

    def create_lead(self, payload: LeadCreate) -> Lead:
        now = utc_now()
        consent_recorded_at = (
            ensure_utc(payload.consent_recorded_at)
            if payload.consent_recorded_at is not None
            else (now if payload.outreach_consent else None)
        )
        opted_out_at = (
            ensure_utc(payload.opted_out_at)
            if payload.opted_out_at is not None
            else (now if payload.opted_out else None)
        )

        lead = Lead(
            full_name=payload.full_name,
            phone_number=payload.phone_number,
            email=str(payload.email) if payload.email is not None else None,
            insurance_category=payload.insurance_category,
            lead_status=payload.lead_status,
            qualification_status=payload.qualification_status,
            outreach_consent=payload.outreach_consent,
            opted_out=payload.opted_out,
            consent_source=payload.consent_source,
            consent_recorded_at=consent_recorded_at,
            opted_out_at=opted_out_at,
            timezone=payload.timezone,
        )

        self.repository.add(lead)
        try:
            self.session.commit()
        except IntegrityError as exc:
            self.session.rollback()
            raise ConflictError("A lead with this phone number already exists.") from exc
        self.session.refresh(lead)
        return lead

    def update_lead(self, lead_id: uuid.UUID, payload: LeadUpdate) -> Lead:
        lead = self.get_lead(lead_id)
        updates = payload.model_dump(exclude_unset=True)
        now = utc_now()

        # Security invariant: ordinary PATCH cannot silently clear an existing opt-out.
        if lead.opted_out and updates.get("opted_out") is False:
            raise AppError(
                "Cannot clear an existing opt-out via ordinary lead update.",
                status_code=status.HTTP_403_FORBIDDEN,
                error_code="opt_out_immutable",
            )

        for field_name, value in updates.items():
            if field_name in ("consent_recorded_at", "opted_out_at") and value is not None:
                value = ensure_utc(value)
            if field_name == "email" and value is not None:
                value = str(value)
            setattr(lead, field_name, value)

        if lead.outreach_consent and lead.consent_recorded_at is None:
            lead.consent_recorded_at = now
        if lead.opted_out and lead.opted_out_at is None:
            lead.opted_out_at = now

        try:
            self.session.commit()
        except IntegrityError as exc:
            self.session.rollback()
            raise ConflictError("Lead update violates a uniqueness or data constraint.") from exc
        self.session.refresh(lead)
        return lead
