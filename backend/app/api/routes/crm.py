"""CRM contact lookup, sync record listing, and manual sync endpoints."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.dependencies import get_crm_provider, get_db_session
from app.integrations.crm.base import CRMProvider
from app.integrations.crm.mock_provider import MockCRMProvider
from app.models import CrmSyncRecord
from app.models.enums import CrmSyncStatus
from app.schemas.common import PageMeta, PaginatedResponse
from app.services.crm.synchronization_service import CrmSynchronizationService

router = APIRouter(prefix="/crm", tags=["crm"])


def _serialize_sync(rec: CrmSyncRecord) -> dict[str, Any]:
    return {
        "id": str(rec.id),
        "lead_id": str(rec.lead_id),
        "provider": rec.provider,
        "external_record_id": rec.external_record_id,
        "sync_status": rec.sync_status.value,
        "last_synced_version": rec.last_synced_version,
        "attempt_count": rec.attempt_count,
        "next_retry_at": rec.next_retry_at.isoformat() if rec.next_retry_at else None,
        "last_synced_at": rec.last_synced_at.isoformat() if rec.last_synced_at else None,
        "last_error": rec.last_error,
        "is_simulated": rec.is_simulated,
    }


@router.get("/contacts", summary="List contacts from the active CRM provider")
def list_crm_contacts(
    provider: CRMProvider = Depends(get_crm_provider),
) -> dict[str, Any]:
    if isinstance(provider, MockCRMProvider):
        contacts = provider.list_contacts()
        return {
            "provider": provider.provider_name,
            "is_simulated": True,
            "items": [{"external_id": c.external_id, "properties": c.properties} for c in contacts],
        }
    return {
        "provider": provider.provider_name,
        "is_simulated": False,
        "items": [],
        "note": "Use /api/v1/crm/sync-records for live synced contact references.",
    }


@router.get("/sync-records", summary="List persisted CRM synchronization records")
def list_sync_records(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    sync_status: CrmSyncStatus | None = Query(default=None),
    session: Session = Depends(get_db_session),
) -> PaginatedResponse[dict[str, Any]]:
    filters = [CrmSyncRecord.sync_status == sync_status] if sync_status else []
    count_stmt = select(func.count(CrmSyncRecord.id))
    items_stmt = select(CrmSyncRecord).order_by(CrmSyncRecord.updated_at.desc())
    if filters:
        count_stmt = count_stmt.where(*filters)
        items_stmt = items_stmt.where(*filters)
    total = session.execute(count_stmt).scalar_one()
    items = list(session.execute(items_stmt.limit(limit).offset(offset)).scalars().all())
    return PaginatedResponse(
        items=[_serialize_sync(i) for i in items],
        meta=PageMeta(
            total=total, limit=limit, offset=offset, has_more=(offset + len(items)) < total
        ),
    )


@router.get("/leads/{lead_id}/status", summary="Get CRM sync status for a lead")
def get_lead_crm_status(
    lead_id: uuid.UUID,
    session: Session = Depends(get_db_session),
) -> dict[str, Any]:
    rows = list(
        session.execute(select(CrmSyncRecord).where(CrmSyncRecord.lead_id == lead_id))
        .scalars()
        .all()
    )
    return {"lead_id": str(lead_id), "records": [_serialize_sync(r) for r in rows]}


@router.post("/leads/{lead_id}/sync", summary="Trigger idempotent CRM sync for a lead")
def sync_lead_to_crm(
    lead_id: uuid.UUID,
    force: bool = Query(default=False),
    session: Session = Depends(get_db_session),
    provider: CRMProvider = Depends(get_crm_provider),
) -> dict[str, Any]:
    outcome = CrmSynchronizationService(session, provider).sync_lead(lead_id, force=force)
    return {
        "action": outcome.action,
        "record": _serialize_sync(outcome.record),
    }
