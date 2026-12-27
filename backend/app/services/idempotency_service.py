"""Scoped client idempotency key validation and storage."""

from __future__ import annotations

import hashlib
import json
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError
from app.models.idempotency_record import IdempotencyRecord


def compute_request_hash(payload: dict[str, Any]) -> str:
    """Compute a stable SHA-256 hash for a canonical JSON request payload."""
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def lookup_idempotency_record(
    session: Session,
    *,
    scope: str,
    caller_id: str,
    idempotency_key: str,
    request_hash: str,
) -> IdempotencyRecord | None:
    """Return existing record if key & payload match; raise 409 if payload differs."""
    existing = session.execute(
        select(IdempotencyRecord).where(
            IdempotencyRecord.scope == scope,
            IdempotencyRecord.caller_id == caller_id,
            IdempotencyRecord.idempotency_key == idempotency_key,
        )
    ).scalar_one_or_none()

    if existing is None:
        return None
    if existing.request_hash != request_hash:
        raise ConflictError("Idempotency key was already used with a different request payload.")
    return existing


def store_idempotency_record(
    session: Session,
    *,
    scope: str,
    caller_id: str,
    idempotency_key: str,
    request_hash: str,
    resource_type: str,
    resource_id: uuid.UUID,
    response_snapshot: dict[str, Any],
) -> IdempotencyRecord:
    record = IdempotencyRecord(
        scope=scope,
        caller_id=caller_id,
        idempotency_key=idempotency_key,
        request_hash=request_hash,
        resource_type=resource_type,
        resource_id=resource_id,
        response_snapshot=response_snapshot,
    )
    session.add(record)
    return record
