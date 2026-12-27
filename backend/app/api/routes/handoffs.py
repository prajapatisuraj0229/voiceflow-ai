"""Human representative handoff task workflow endpoints."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.dependencies import get_db_session
from app.core.exceptions import NotFoundError
from app.models import HumanHandoff
from app.models.enums import HandoffStatus
from app.schemas.common import PageMeta, PaginatedResponse
from app.services.activity_service import record_lead_activity
from app.utils.datetime_utils import utc_now

router = APIRouter(prefix="/handoffs", tags=["handoffs"])


class AssignRequest(BaseModel):
    assigned_to: str = Field(min_length=1, max_length=128)


class CompleteRequest(BaseModel):
    resolution_notes: str | None = Field(default=None, max_length=1000)


def _serialize(h: HumanHandoff) -> dict[str, Any]:
    return {
        "id": str(h.id),
        "conversation_id": str(h.conversation_id),
        "lead_id": str(h.lead_id),
        "task_category": h.task_category,
        "reason": h.reason,
        "priority": h.priority.value,
        "status": h.status.value,
        "assigned_to": h.assigned_to,
        "acknowledged_at": h.acknowledged_at.isoformat() if h.acknowledged_at else None,
        "completed_at": h.completed_at.isoformat() if h.completed_at else None,
        "resolution_notes": h.resolution_notes,
        "summary_snapshot": h.summary_snapshot,
        "created_at": h.created_at.isoformat(),
        "updated_at": h.updated_at.isoformat(),
    }


@router.get("", summary="List human handoff tasks")
def list_handoffs(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    status_filter: HandoffStatus | None = Query(default=None, alias="status"),
    session: Session = Depends(get_db_session),
) -> PaginatedResponse[dict[str, Any]]:
    filters = [HumanHandoff.status == status_filter] if status_filter else []
    count_stmt = select(func.count(HumanHandoff.id))
    items_stmt = select(HumanHandoff).order_by(HumanHandoff.created_at.desc())
    if filters:
        count_stmt = count_stmt.where(*filters)
        items_stmt = items_stmt.where(*filters)
    total = session.execute(count_stmt).scalar_one()
    items = list(session.execute(items_stmt.limit(limit).offset(offset)).scalars().all())
    return PaginatedResponse(
        items=[_serialize(i) for i in items],
        meta=PageMeta(
            total=total, limit=limit, offset=offset, has_more=(offset + len(items)) < total
        ),
    )


@router.get("/{handoff_id}", summary="Get handoff task detail")
def get_handoff(
    handoff_id: uuid.UUID, session: Session = Depends(get_db_session)
) -> dict[str, Any]:
    h = session.get(HumanHandoff, handoff_id)
    if h is None:
        raise NotFoundError(f"Handoff {handoff_id} was not found.")
    return _serialize(h)


@router.post("/{handoff_id}/assign", summary="Assign handoff task to a representative")
def assign_handoff(
    handoff_id: uuid.UUID,
    payload: AssignRequest,
    session: Session = Depends(get_db_session),
) -> dict[str, Any]:
    h = session.get(HumanHandoff, handoff_id)
    if h is None:
        raise NotFoundError(f"Handoff {handoff_id} was not found.")
    h.assigned_to = payload.assigned_to
    record_lead_activity(
        session,
        lead_id=h.lead_id,
        event_type="HandoffAssigned",
        source="operator",
        operation_id=str(h.id),
        description=f"Handoff assigned to {payload.assigned_to}.",
    )
    session.commit()
    return _serialize(h)


@router.post("/{handoff_id}/acknowledge", summary="Acknowledge a handoff task")
def acknowledge_handoff(
    handoff_id: uuid.UUID,
    session: Session = Depends(get_db_session),
) -> dict[str, Any]:
    h = session.get(HumanHandoff, handoff_id)
    if h is None:
        raise NotFoundError(f"Handoff {handoff_id} was not found.")
    h.status = HandoffStatus.IN_REVIEW
    h.acknowledged_at = utc_now()
    session.commit()
    return _serialize(h)


@router.post("/{handoff_id}/complete", summary="Complete a handoff task")
def complete_handoff(
    handoff_id: uuid.UUID,
    payload: CompleteRequest,
    session: Session = Depends(get_db_session),
) -> dict[str, Any]:
    h = session.get(HumanHandoff, handoff_id)
    if h is None:
        raise NotFoundError(f"Handoff {handoff_id} was not found.")
    h.status = HandoffStatus.RESOLVED
    h.completed_at = utc_now()
    h.resolution_notes = payload.resolution_notes
    record_lead_activity(
        session,
        lead_id=h.lead_id,
        event_type="HandoffCompleted",
        source="operator",
        operation_id=str(h.id),
        description="Human handoff task completed.",
    )
    session.commit()
    return _serialize(h)
