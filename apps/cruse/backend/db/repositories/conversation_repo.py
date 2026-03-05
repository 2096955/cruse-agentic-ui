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

"""Async repository for Conversation operations."""

from __future__ import annotations

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from apps.cruse.backend.db.models import Conversation


class ConversationRepository:
    """Handles persistence for :class:`Conversation` entities."""

    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def create(
        self,
        conversation_id: str,
        user_clerk_id: str | None,
        agent_network: str,
        title: str | None = None,
    ) -> Conversation:
        """Create a new conversation.

        The caller supplies the ``conversation_id`` (a UUID string).

        Returns the persisted :class:`Conversation` instance.
        """
        conversation = Conversation(
            id=conversation_id,
            user_clerk_id=user_clerk_id,
            agent_network=agent_network,
            title=title,
        )
        self._db.add(conversation)
        await self._db.flush()
        return conversation

    async def get(self, conversation_id: str) -> Conversation | None:
        """Return the conversation with the given ID, or ``None``."""
        result = await self._db.execute(
            select(Conversation).where(Conversation.id == conversation_id)
        )
        return result.scalar_one_or_none()

    async def list_for_user(
        self,
        user_clerk_id: str,
        limit: int = 50,
    ) -> list[Conversation]:
        """Return conversations for a user, most recent first."""
        result = await self._db.execute(
            select(Conversation)
            .where(
                Conversation.user_clerk_id == user_clerk_id,
                Conversation.is_active.is_(True),
            )
            .order_by(Conversation.updated_at.desc())
            .limit(limit)
        )
        return list(result.scalars().all())

    async def deactivate(self, conversation_id: str) -> None:
        """Soft-delete a conversation by setting ``is_active = False``."""
        await self._db.execute(
            update(Conversation)
            .where(Conversation.id == conversation_id)
            .values(is_active=False, updated_at=func.now())
        )
        await self._db.flush()
