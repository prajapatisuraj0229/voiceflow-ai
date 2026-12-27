"""Lead management endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.dependencies import get_db_session
from app.models.enums import InsuranceCategory, LeadStatus
from app.models.lead_activity_event import LeadActivityEvent
from app.models.lead_qualification import LeadQualification
from app.schemas.common import PageMeta, PaginatedResponse
from app.schemas.lead import LeadCreate, LeadRead, LeadUpdate
from app.services.lead_service import LeadService

router = APIRouter(prefix="/leads", tags=["leads"])


@router.get(
    "",
    response_model=PaginatedResponse[LeadRead],
    summary="List leads",
)
def list_leads(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    lead_status: LeadStatus | None = Query(default=None),
    insurance_category: InsuranceCategory | None = Query(default=None),
    session: Session = Depends(get_db_session),
) -> PaginatedResponse[LeadRead]:
    service = LeadService(session)
    items, total = service.list_leads(
        limit=limit,
        offset=offset,
        lead_status=lead_status,
        insurance_category=insurance_category,
    )
    return PaginatedResponse(
        items=[LeadRead.model_validate(item) for item in items],
        meta=PageMeta(
            total=total,
            limit=limit,
            offset=offset,
            has_more=(offset + len(items)) < total,
        ),
    )


@router.post(
    "",
    response_model=LeadRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create a lead",
)
def create_lead(
    payload: LeadCreate,
    session: Session = Depends(get_db_session),
) -> LeadRead:
    lead = LeadService(session).create_lead(payload)
    return LeadRead.model_validate(lead)


@router.get(
    "/{lead_id}",
    response_model=LeadRead,
    summary="Get a lead by ID",
)
def get_lead(
    lead_id: uuid.UUID,
    session: Session = Depends(get_db_session),
) -> LeadRead:
    lead = LeadService(session).get_lead(lead_id)
    return LeadRead.model_validate(lead)


@router.patch(
    "/{lead_id}",
    response_model=LeadRead,
    summary="Update a lead",
)
def update_lead(
    lead_id: uuid.UUID,
    payload: LeadUpdate,
    session: Session = Depends(get_db_session),
) -> LeadRead:
    lead = LeadService(session).update_lead(lead_id, payload)
    return LeadRead.model_validate(lead)


@router.get(
    "/{lead_id}/qualification",
    summary="Get the latest deterministic qualification record for a lead",
)
def get_lead_qualification(
    lead_id: uuid.UUID,
    session: Session = Depends(get_db_session),
) -> dict[str, object]:
    lead = LeadService(session).get_lead(lead_id)
    latest = session.execute(
        select(LeadQualification)
        .where(LeadQualification.lead_id == lead.id)
        .order_by(LeadQualification.evaluated_at.desc())
        .limit(1)
    ).scalar_one_or_none()
    if latest is None:
        return {"lead_id": str(lead.id), "qualification": None}
    return {
        "lead_id": str(lead.id),
        "qualification": {
            "id": str(latest.id),
            "status": latest.status.value,
            "priority_score": latest.priority_score,
            "reasons": latest.reasons,
            "evaluated_attributes": latest.evaluated_attributes,
            "evaluated_at": latest.evaluated_at.isoformat(),
        },
    }


@router.get(
    "/{lead_id}/activity",
    summary="Chronological, paginated workflow activity timeline for a lead",
)
def get_lead_activity(
    lead_id: uuid.UUID,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    session: Session = Depends(get_db_session),
) -> PaginatedResponse[dict[str, object]]:
    lead = LeadService(session).get_lead(lead_id)
    total = session.execute(
        select(func.count(LeadActivityEvent.id)).where(LeadActivityEvent.lead_id == lead.id)
    ).scalar_one()
    rows = list(
        session.execute(
            select(LeadActivityEvent)
            .where(LeadActivityEvent.lead_id == lead.id)
            .order_by(LeadActivityEvent.created_at.asc(), LeadActivityEvent.id.asc())
            .limit(limit)
            .offset(offset)
        )
        .scalars()
        .all()
    )
    return PaginatedResponse(
        items=[
            {
                "id": str(r.id),
                "event_type": r.event_type,
                "source": r.source,
                "operation_id": r.operation_id,
                "description": r.description,
                "metadata": r.sanitized_metadata,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ],
        meta=PageMeta(
            total=total,
            limit=limit,
            offset=offset,
            has_more=(offset + len(rows)) < total,
        ),
    )
