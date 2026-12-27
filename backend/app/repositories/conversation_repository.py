"""Data-access operations for Conversation records."""

from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.conversation import Conversation
from app.models.enums import ConversationChannel, ConversationStatus


class ConversationRepository:
    """SQLAlchemy repository encapsulating conversation queries."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def list(
        self,
        *,
        limit: int,
        offset: int,
        lead_id: uuid.UUID | None = None,
        channel: ConversationChannel | None = None,
        status: ConversationStatus | None = None,
    ) -> tuple[list[Conversation], int]:
        filters = []
        if lead_id is not None:
            filters.append(Conversation.lead_id == lead_id)
        if channel is not None:
            filters.append(Conversation.channel == channel)
        if status is not None:
            filters.append(Conversation.status == status)

        count_stmt = select(func.count(Conversation.id))
        items_stmt = select(Conversation).order_by(
            Conversation.created_at.desc(),
            Conversation.id.asc(),
        )

        if filters:
            count_stmt = count_stmt.where(*filters)
            items_stmt = items_stmt.where(*filters)

        total = self.session.execute(count_stmt).scalar_one()
        items = list(self.session.execute(items_stmt.limit(limit).offset(offset)).scalars().all())
        return items, total
