"""Data-access operations for Lead records."""

from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.enums import InsuranceCategory, LeadStatus
from app.models.lead import Lead


class LeadRepository:
    """SQLAlchemy repository encapsulating lead persistence."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def get_by_id(self, lead_id: uuid.UUID) -> Lead | None:
        return self.session.get(Lead, lead_id)

    def get_by_phone_number(self, phone_number: str) -> Lead | None:
        stmt = select(Lead).where(Lead.phone_number == phone_number)
        return self.session.execute(stmt).scalar_one_or_none()

    def list(
        self,
        *,
        limit: int,
        offset: int,
        lead_status: LeadStatus | None = None,
        insurance_category: InsuranceCategory | None = None,
    ) -> tuple[list[Lead], int]:
        filters = []
        if lead_status is not None:
            filters.append(Lead.lead_status == lead_status)
        if insurance_category is not None:
            filters.append(Lead.insurance_category == insurance_category)

        count_stmt = select(func.count(Lead.id))
        items_stmt = select(Lead).order_by(Lead.created_at.desc(), Lead.id.asc())

        if filters:
            count_stmt = count_stmt.where(*filters)
            items_stmt = items_stmt.where(*filters)

        total = self.session.execute(count_stmt).scalar_one()
        items = list(self.session.execute(items_stmt.limit(limit).offset(offset)).scalars().all())
        return items, total

    def add(self, lead: Lead) -> Lead:
        self.session.add(lead)
        return lead
