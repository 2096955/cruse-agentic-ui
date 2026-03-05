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

"""Repository for message feedback and feedback report persistence."""

from __future__ import annotations

from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from apps.cruse.backend.db.models import FeedbackReport, MessageFeedback


class FeedbackRepository:
    """Async repository wrapping all feedback-related database operations.

    Parameters
    ----------
    db : AsyncSession
        An active SQLAlchemy async session used for all queries and writes.
    """

    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    # ------------------------------------------------------------------
    # MessageFeedback
    # ------------------------------------------------------------------

    async def create_message_feedback(
        self,
        message_id: str,
        user_clerk_id: str,
        rating: int,
        comment: str | None = None,
    ) -> MessageFeedback:
        """Create a new feedback record for a message.

        Parameters
        ----------
        message_id : str
            UUID of the message being rated.
        user_clerk_id : str
            Clerk ID of the user submitting feedback.
        rating : int
            Numeric rating (e.g. 1 for thumbs-up, -1 for thumbs-down).
        comment : str | None, optional
            Free-text comment accompanying the rating.

        Returns
        -------
        MessageFeedback
            The newly created feedback row (with ``id`` populated after flush).
        """
        feedback = MessageFeedback(
            message_id=message_id,
            user_clerk_id=user_clerk_id,
            rating=rating,
            comment=comment,
        )
        self._db.add(feedback)
        await self._db.flush()
        return feedback

    async def list_for_message(self, message_id: str) -> list[MessageFeedback]:
        """Return all feedback entries for a given message.

        Parameters
        ----------
        message_id : str
            UUID of the message whose feedback should be retrieved.

        Returns
        -------
        list[MessageFeedback]
            Feedback rows ordered by creation time (ascending).
        """
        stmt = (
            select(MessageFeedback)
            .where(MessageFeedback.message_id == message_id)
            .order_by(MessageFeedback.created_at.asc())
        )
        result = await self._db.execute(stmt)
        return list(result.scalars().all())

    # ------------------------------------------------------------------
    # FeedbackReport
    # ------------------------------------------------------------------

    async def create_report(
        self,
        report_date: date,
        total_feedback: int,
        avg_rating: float | None,
        context: dict | None = None,
    ) -> FeedbackReport:
        """Create a daily aggregated feedback report.

        Parameters
        ----------
        report_date : date
            The calendar date this report covers.
        total_feedback : int
            Total number of feedback entries for the date.
        avg_rating : float | None
            Average rating across all feedback for the date.
        context : dict | None, optional
            Arbitrary JSON metadata for the report.

        Returns
        -------
        FeedbackReport
            The persisted report row.
        """
        report = FeedbackReport(
            report_date=report_date,
            total_feedback=total_feedback,
            avg_rating=avg_rating,
            context=context,
        )
        self._db.add(report)
        await self._db.flush()
        return report
