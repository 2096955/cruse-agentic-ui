"""Repository for Message operations."""

import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from apps.cruse.backend.database.models import Message


class MessageRepo:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def create(self, session_id: str, role: str, content: str, metadata: dict | None = None) -> Message:
        msg = Message(
            id=str(uuid.uuid4()),
            session_id=session_id,
            role=role,
            content=content,
            timestamp=datetime.now(timezone.utc),
            metadata_=metadata or {},
        )
        self.db.add(msg)
        await self.db.flush()
        return msg

    async def list_for_session(self, session_id: str) -> list[Message]:
        result = await self.db.execute(
            select(Message)
            .where(Message.session_id == session_id)
            .order_by(Message.timestamp)
        )
        return list(result.scalars().all())
