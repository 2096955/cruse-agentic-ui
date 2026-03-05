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

"""Repository for HTTP request logging."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from apps.cruse.backend.db.models import RequestLog


class RequestLogRepository:
    """Async repository wrapping all request-log database operations.

    Parameters
    ----------
    db : AsyncSession
        An active SQLAlchemy async session used for all queries and writes.
    """

    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def log(
        self,
        user_clerk_id: str | None,
        endpoint: str,
        method: str,
        status_code: int,
        duration_ms: float | None = None,
        conversation_id: str | None = None,
    ) -> RequestLog:
        """Persist a single HTTP request log entry.

        Parameters
        ----------
        user_clerk_id : str | None
            Clerk ID of the authenticated user, or ``None`` for anonymous
            requests.
        endpoint : str
            The request path (e.g. ``/api/v1/chat``).
        method : str
            HTTP method (``GET``, ``POST``, etc.).
        status_code : int
            HTTP response status code.
        duration_ms : float | None, optional
            Wall-clock duration of the request in milliseconds.
        conversation_id : str | None, optional
            Associated conversation UUID, if applicable.

        Returns
        -------
        RequestLog
            The newly created log row.
        """
        entry = RequestLog(
            user_clerk_id=user_clerk_id,
            endpoint=endpoint,
            method=method,
            status_code=status_code,
            duration_ms=duration_ms,
            conversation_id=conversation_id,
        )
        self._db.add(entry)
        await self._db.flush()
        return entry

    async def list_recent(self, limit: int = 100) -> list[RequestLog]:
        """Return the most recent request log entries.

        Parameters
        ----------
        limit : int
            Maximum number of rows to return (default 100).

        Returns
        -------
        list[RequestLog]
            Log entries ordered newest-first.
        """
        stmt = (
            select(RequestLog)
            .order_by(RequestLog.created_at.desc())
            .limit(limit)
        )
        result = await self._db.execute(stmt)
        return list(result.scalars().all())
