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

"""Async repository for User CRUD operations."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from apps.cruse.backend.db.models import User


class UserRepository:
    """Handles persistence for :class:`User` entities."""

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

    async def upsert(
        self,
        clerk_id: str,
        email: str | None = None,
        display_name: str | None = None,
    ) -> User:
        """Insert a new user or update email/display_name on conflict.

        Uses ``INSERT ... ON CONFLICT DO UPDATE`` with
        ``index_elements=["clerk_id"]`` for an atomic upsert.

        Returns the persisted :class:`User` instance.
        """
        values: dict = {"clerk_id": clerk_id}
        if email is not None:
            values["email"] = email
        if display_name is not None:
            values["display_name"] = display_name

        set_clause: dict = {}
        if email is not None:
            set_clause["email"] = email
        if display_name is not None:
            set_clause["display_name"] = display_name

        dialect = self._dialect_name()
        if dialect == "sqlite":
            insert_fn = sqlite_insert
        else:
            insert_fn = pg_insert

        stmt = insert_fn(User).values(**values)

        if set_clause:
            stmt = stmt.on_conflict_do_update(
                index_elements=["clerk_id"],
                set_=set_clause,
            )
        else:
            stmt = stmt.on_conflict_do_nothing(index_elements=["clerk_id"])

        await self._db.execute(stmt)
        await self._db.flush()

        # Re-fetch to return a mapped ORM instance.
        return await self.get(clerk_id)  # type: ignore[return-value]

    async def get(self, clerk_id: str) -> User | None:
        """Return the user with the given Clerk ID, or ``None``."""
        result = await self._db.execute(
            select(User).where(User.clerk_id == clerk_id)
        )
        return result.scalar_one_or_none()

    async def count(self) -> int:
        """Return the total number of registered users."""
        result = await self._db.execute(select(func.count(User.clerk_id)))
        return result.scalar() or 0
