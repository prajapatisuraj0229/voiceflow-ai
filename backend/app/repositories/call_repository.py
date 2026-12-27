"""Data-access operations for Call records."""

from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.call import Call
from app.models.enums import CallStatus


class CallRepository:
    """SQLAlchemy repository encapsulating call queries."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def list(
        self,
        *,
        limit: int,
        offset: int,
        lead_id: uuid.UUID | None = None,
        status: CallStatus | None = None,
    ) -> tuple[list[Call], int]:
        filters = []
        if lead_id is not None:
            filters.append(Call.lead_id == lead_id)
        if status is not None:
            filters.append(Call.status == status)

        count_stmt = select(func.count(Call.id))
        items_stmt = select(Call).order_by(Call.created_at.desc(), Call.id.asc())

        if filters:
            count_stmt = count_stmt.where(*filters)
            items_stmt = items_stmt.where(*filters)

        total = self.session.execute(count_stmt).scalar_one()
        items = list(self.session.execute(items_stmt.limit(limit).offset(offset)).scalars().all())
        return items, total
