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

"""Async repository for daily usage / rate-limit persistence.

The :meth:`increment_and_check` method uses an atomic
``INSERT ... ON CONFLICT DO UPDATE ... WHERE`` to eliminate the TOCTOU
race condition present in read-then-write approaches.
"""

from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from apps.cruse.backend.db.models import DailyUsage


class UsageRepository:
    """Handles persistence for :class:`DailyUsage` rate-limit records."""

    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _dialect_name(self) -> str:
        """Return the dialect name ('postgresql', 'sqlite', etc.)."""
        from apps.cruse.backend.db.engine import get_dialect_name
        return get_dialect_name()

    @staticmethod
    def _today() -> date:
        return datetime.now(timezone.utc).date()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def increment_and_check(
        self,
        user_clerk_id: str,
        max_requests: int = 50,
    ) -> tuple[bool, int]:
        """Atomically increment the daily counter and check the limit.

        Uses a single ``INSERT ... ON CONFLICT DO UPDATE ... WHERE`` so that
        the increment only succeeds when ``request_count < max_requests``,
        eliminating the TOCTOU race condition.

        Returns:
            A tuple ``(allowed, remaining)`` where *allowed* is ``True`` if
            the request was counted (i.e. user is within limits) and
            *remaining* is the number of requests left for today.
        """
        today = self._today()
        dialect = self._dialect_name()

        if dialect == "sqlite":
            insert_fn = sqlite_insert
        else:
            insert_fn = pg_insert

        stmt = (
            insert_fn(DailyUsage)
            .values(
                user_clerk_id=user_clerk_id,
                usage_date=today,
                request_count=1,
                max_requests=max_requests,
            )
            .on_conflict_do_update(
                index_elements=["user_clerk_id", "usage_date"],
                set_={"request_count": DailyUsage.request_count + 1},
                where=DailyUsage.request_count < max_requests,
            )
            .returning(DailyUsage.request_count)
        )

        result = await self._db.execute(stmt)
        row = result.fetchone()
        await self._db.flush()

        if row is not None:
            new_count: int = row[0]
            return True, max(0, max_requests - new_count)

        # No row returned — limit already reached.  Fetch the current count
        # so the caller can report accurate remaining info.
        current = await self._db.execute(
            select(DailyUsage.request_count).where(
                DailyUsage.user_clerk_id == user_clerk_id,
                DailyUsage.usage_date == today,
            )
        )
        current_count = current.scalar() or 0
        return False, max(0, max_requests - current_count)

    async def get_remaining(
        self,
        user_clerk_id: str,
        max_requests: int = 50,
    ) -> tuple[int, int]:
        """Return ``(remaining, limit)`` for the current day.  Read-only."""
        today = self._today()
        result = await self._db.execute(
            select(DailyUsage.request_count).where(
                DailyUsage.user_clerk_id == user_clerk_id,
                DailyUsage.usage_date == today,
            )
        )
        count = result.scalar() or 0
        return max(0, max_requests - count), max_requests

    async def sync_from_memory(
        self,
        user_clerk_id: str,
        count: int,
        max_requests: int = 50,
    ) -> None:
        """Upsert the daily counter from an in-memory value.

        Used by the rate-limiter flush to persist in-memory counters back
        to the database.
        """
        today = self._today()
        dialect = self._dialect_name()

        if dialect == "sqlite":
            insert_fn = sqlite_insert
        else:
            insert_fn = pg_insert

        stmt = (
            insert_fn(DailyUsage)
            .values(
                user_clerk_id=user_clerk_id,
                usage_date=today,
                request_count=count,
                max_requests=max_requests,
            )
            .on_conflict_do_update(
                index_elements=["user_clerk_id", "usage_date"],
                set_={
                    "request_count": count,
                    "max_requests": max_requests,
                },
            )
        )

        await self._db.execute(stmt)
        await self._db.flush()
