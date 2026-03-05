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

"""Async repository for API key (BYOK) operations.

Every method accepts ``user_clerk_id`` and filters by it to enforce
authorization at the data-access layer.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from apps.cruse.backend.db.models import ApiKey


class ApiKeyRepository:
    """Handles persistence for :class:`ApiKey` entities."""

    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _dialect_name(self) -> str:
        """Return the dialect name ('postgresql', 'sqlite', etc.)."""
        from apps.cruse.backend.db.engine import get_dialect_name
        return get_dialect_name()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def store(
        self,
        user_clerk_id: str,
        provider: str,
        encrypted_key: str,
        key_version: int = 1,
        label: str | None = None,
    ) -> ApiKey:
        """Store (or update) an encrypted API key for a user + provider pair.

        Uses ``INSERT ... ON CONFLICT DO UPDATE`` with
        ``index_elements=["user_clerk_id", "provider"]``.

        Returns the persisted :class:`ApiKey` instance.
        """
        dialect = self._dialect_name()
        if dialect == "sqlite":
            insert_fn = sqlite_insert
        else:
            insert_fn = pg_insert

        values: dict = {
            "user_clerk_id": user_clerk_id,
            "provider": provider,
            "encrypted_key": encrypted_key,
            "key_version": key_version,
            "is_valid": True,
        }
        if label is not None:
            values["label"] = label

        set_clause: dict = {
            "encrypted_key": encrypted_key,
            "key_version": key_version,
            "is_valid": True,
        }
        if label is not None:
            set_clause["label"] = label

        stmt = (
            insert_fn(ApiKey)
            .values(**values)
            .on_conflict_do_update(
                index_elements=["user_clerk_id", "provider"],
                set_=set_clause,
            )
        )

        await self._db.execute(stmt)
        await self._db.flush()

        # Re-fetch to return a mapped ORM instance.
        return await self.get(user_clerk_id, provider)  # type: ignore[return-value]

    async def list_for_user(self, user_clerk_id: str) -> list[ApiKey]:
        """Return all API keys belonging to the given user."""
        result = await self._db.execute(
            select(ApiKey).where(ApiKey.user_clerk_id == user_clerk_id)
        )
        return list(result.scalars().all())

    async def get(self, user_clerk_id: str, provider: str) -> ApiKey | None:
        """Return the API key for a specific user + provider, or ``None``."""
        result = await self._db.execute(
            select(ApiKey).where(
                ApiKey.user_clerk_id == user_clerk_id,
                ApiKey.provider == provider,
            )
        )
        return result.scalar_one_or_none()

    async def delete(self, user_clerk_id: str, provider: str) -> bool:
        """Delete the API key for a user + provider.

        Returns ``True`` if a row was actually deleted.
        """
        result = await self._db.execute(
            delete(ApiKey).where(
                ApiKey.user_clerk_id == user_clerk_id,
                ApiKey.provider == provider,
            )
        )
        await self._db.flush()
        return (result.rowcount or 0) > 0

    async def mark_used(self, user_clerk_id: str, provider: str) -> None:
        """Update ``last_used_at`` to the current UTC time."""
        await self._db.execute(
            update(ApiKey)
            .where(
                ApiKey.user_clerk_id == user_clerk_id,
                ApiKey.provider == provider,
            )
            .values(last_used_at=datetime.now(timezone.utc), updated_at=func.now())
        )
        await self._db.flush()
