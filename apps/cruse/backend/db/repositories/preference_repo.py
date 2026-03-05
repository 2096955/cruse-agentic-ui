# Copyright 2025 CRUSE Contributors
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

"""Repository for user preference persistence with upsert support."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from apps.cruse.backend.db.models import UserPreference


class PreferenceRepository:
    """Async repository wrapping all user-preference database operations.

    Parameters
    ----------
    db : AsyncSession
        An active SQLAlchemy async session used for all queries and writes.
    """

    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def upsert(self, user_clerk_id: str, settings: dict) -> UserPreference:
        """Insert or update a user's preference row.

        On PostgreSQL this uses a native ``INSERT ... ON CONFLICT`` statement
        targeting the ``user_clerk_id`` unique constraint.  For SQLite (used in
        tests) the method falls back to a manual select-then-insert/update
        pattern so that the same repository code works against both dialects.

        Parameters
        ----------
        user_clerk_id : str
            Clerk ID of the user whose preferences are being saved.
        settings : dict
            JSON-serialisable dictionary of preference key/value pairs.

        Returns
        -------
        UserPreference
            The created or updated preference row.
        """
        from apps.cruse.backend.db.engine import get_dialect_name
        dialect_name = get_dialect_name()

        if dialect_name == "sqlite":
            # SQLite does not support the PostgreSQL INSERT ... ON CONFLICT
            # syntax exposed by ``pg_insert``, so we fall back to a manual
            # check-and-update pattern.
            existing = await self.get(user_clerk_id)
            if existing is not None:
                existing.settings = settings
                self._db.add(existing)
                await self._db.flush()
                return existing

            pref = UserPreference(
                user_clerk_id=user_clerk_id,
                settings=settings,
            )
            self._db.add(pref)
            await self._db.flush()
            return pref

        # PostgreSQL path: INSERT ... ON CONFLICT DO UPDATE
        stmt = pg_insert(UserPreference).values(
            user_clerk_id=user_clerk_id,
            settings=settings,
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=["user_clerk_id"],
            set_={"settings": stmt.excluded.settings},
        )
        await self._db.execute(stmt)
        await self._db.flush()

        # Re-fetch so the caller receives a fully-populated ORM instance.
        return await self.get(user_clerk_id)  # type: ignore[return-value]

    async def get(self, user_clerk_id: str) -> UserPreference | None:
        """Fetch a single user's preferences.

        Parameters
        ----------
        user_clerk_id : str
            Clerk ID of the user to look up.

        Returns
        -------
        UserPreference | None
            The preference row, or ``None`` if one does not exist.
        """
        stmt = select(UserPreference).where(
            UserPreference.user_clerk_id == user_clerk_id
        )
        result = await self._db.execute(stmt)
        return result.scalar_one_or_none()
