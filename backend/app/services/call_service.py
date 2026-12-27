"""Business logic for reading voice call records."""

from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from app.models.call import Call
from app.models.enums import CallStatus
from app.repositories.call_repository import CallRepository


class CallService:
    """Provides read operations over voice call records."""

    def __init__(self, session: Session) -> None:
        self.repository = CallRepository(session)

    def list_calls(
        self,
        *,
        limit: int,
        offset: int,
        lead_id: uuid.UUID | None = None,
        status: CallStatus | None = None,
    ) -> tuple[list[Call], int]:
        return self.repository.list(
            limit=limit,
            offset=offset,
            lead_id=lead_id,
            status=status,
        )
