# Copyright 2024 CRUSE Contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Async repository for Message operations."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from apps.cruse.backend.db.models import Message


class MessageRepository:
    """Handles persistence for :class:`Message` entities."""

    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def create(
        self,
        conversation_id: str,
        role: str,
        content: str,
        metadata: dict | None = None,
    ) -> Message:
        """Create a new message in a conversation.

        Generates a UUID for the message ID and sets ``created_at`` to
        the current UTC time.

        Returns the persisted :class:`Message` instance.
        """
        message = Message(
            id=str(uuid4()),
            conversation_id=conversation_id,
            role=role,
            content=content,
            metadata_=metadata or {},
            created_at=datetime.now(timezone.utc),
        )
        self._db.add(message)
        await self._db.flush()
        return message

    async def list_for_conversation(
        self,
        conversation_id: str,
        limit: int = 100,
    ) -> list[Message]:
        """Return messages for a conversation, ordered by creation time.

        Results are in ascending chronological order, capped at *limit*.
        """
        result = await self._db.execute(
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at.asc())
            .limit(limit)
        )
        return list(result.scalars().all())
