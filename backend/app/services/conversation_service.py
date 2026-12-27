"""Business logic for reading conversation threads."""

from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from app.models.conversation import Conversation
from app.models.enums import ConversationChannel, ConversationStatus
from app.repositories.conversation_repository import ConversationRepository


class ConversationService:
    """Provides read operations over customer conversation threads."""

    def __init__(self, session: Session) -> None:
        self.repository = ConversationRepository(session)

    def list_conversations(
        self,
        *,
        limit: int,
        offset: int,
        lead_id: uuid.UUID | None = None,
        channel: ConversationChannel | None = None,
        status: ConversationStatus | None = None,
    ) -> tuple[list[Conversation], int]:
        return self.repository.list(
            limit=limit,
            offset=offset,
            lead_id=lead_id,
            channel=channel,
            status=status,
        )
