"""Rate limiting middleware for CRUSE.

Uses in-memory counters for fast hot-path checks with periodic
async flush to the database for persistence.
"""

import asyncio
import logging
import os
import threading
from datetime import datetime, timedelta, timezone

logger = logging.getLogger(__name__)

# Default limits (configurable via env vars)
MAX_DAILY_REQUESTS = int(os.environ.get("CRUSE_MAX_DAILY_REQUESTS", "50"))
MAX_SESSIONS_PER_HOUR = int(os.environ.get("CRUSE_MAX_SESSIONS_PER_HOUR", "10"))
FLUSH_INTERVAL_SECONDS = 60


class _UserCounter:
    """In-memory counter for a single user."""

    __slots__ = ("count", "window_start", "max_requests")

    def __init__(self, count: int = 0, window_start: datetime | None = None, max_requests: int = MAX_DAILY_REQUESTS):
        self.count = count
        self.window_start = window_start or datetime.now(timezone.utc)
        self.max_requests = max_requests

    def is_expired(self) -> bool:
        return datetime.now(timezone.utc) - self.window_start > timedelta(days=1)

    def reset_if_expired(self) -> None:
        if self.is_expired():
            self.count = 0
            self.window_start = datetime.now(timezone.utc)

    @property
    def remaining(self) -> int:
        return max(0, self.max_requests - self.count)

    @property
    def reset_at(self) -> datetime:
        return self.window_start + timedelta(days=1)


class RateLimiter:
    """In-memory rate limiter with periodic database flush.

    The hot path (check + increment) is O(1) using a dict lookup.
    A background task flushes counters to the database every 60 seconds.
    """

    def __init__(self):
        self._counters: dict[str, _UserCounter] = {}
        self._session_counts: dict[str, list[datetime]] = {}
        self._lock = threading.Lock()
        self._flush_task: asyncio.Task | None = None

    async def start(self) -> None:
        """Start the periodic flush background task."""
        self._flush_task = asyncio.create_task(self._flush_loop())
        logger.info("Rate limiter started (max %d requests/day)", MAX_DAILY_REQUESTS)

    async def stop(self) -> None:
        """Stop the background flush task."""
        if self._flush_task:
            self._flush_task.cancel()
            try:
                await self._flush_task
            except asyncio.CancelledError:
                pass

    def check_message_limit(self, user_id: str) -> dict:
        """Check if a user can send a message.

        :param user_id: The user's ID.
        :return: Dict with remaining, limit, reset_at, and allowed fields.
        """
        with self._lock:
            counter = self._counters.get(user_id)
            if counter is None:
                counter = _UserCounter()
                self._counters[user_id] = counter

            counter.reset_if_expired()

            allowed = counter.remaining > 0
            if allowed:
                counter.count += 1

            return {
                "remaining": counter.remaining,
                "limit": counter.max_requests,
                "reset_at": counter.reset_at.isoformat(),
                "allowed": allowed,
            }

    def check_session_limit(self, user_id: str) -> bool:
        """Check if a user can create a new session.

        :param user_id: The user's ID.
        :return: True if allowed, False if limit exceeded.
        """
        with self._lock:
            now = datetime.now(timezone.utc)
            one_hour_ago = now - timedelta(hours=1)

            timestamps = self._session_counts.get(user_id, [])
            # Remove timestamps older than 1 hour
            timestamps = [t for t in timestamps if t > one_hour_ago]
            timestamps.append(now)
            self._session_counts[user_id] = timestamps

            return len(timestamps) <= MAX_SESSIONS_PER_HOUR

    def get_remaining(self, user_id: str) -> dict:
        """Get the current rate limit info without incrementing.

        :param user_id: The user's ID.
        :return: Dict with remaining, limit, reset_at.
        """
        with self._lock:
            counter = self._counters.get(user_id)
            if counter is None:
                counter = _UserCounter()
                self._counters[user_id] = counter

            counter.reset_if_expired()

            return {
                "remaining": counter.remaining,
                "limit": counter.max_requests,
                "reset_at": counter.reset_at.isoformat(),
            }

    def seed_from_db(self, user_id: str, count: int, window_start: datetime, max_requests: int) -> None:
        """Seed a counter from database values on startup."""
        with self._lock:
            self._counters[user_id] = _UserCounter(count, window_start, max_requests)

    async def _flush_loop(self) -> None:
        """Periodically flush in-memory counters to the database."""
        while True:
            await asyncio.sleep(FLUSH_INTERVAL_SECONDS)
            try:
                await self._flush_to_db()
            except Exception:
                logger.warning("Rate limiter DB flush failed", exc_info=True)

    async def _flush_to_db(self) -> None:
        """Flush in-memory counters to the database for persistence."""
        from apps.cruse.backend.db.engine import get_session_factory

        factory = get_session_factory()
        if factory is None:
            logger.debug("Rate limiter: no DB session factory, skipping flush")
            return

        with self._lock:
            snapshot = {
                uid: (c.count, c.max_requests)
                for uid, c in self._counters.items()
            }

        if not snapshot:
            return

        try:
            from apps.cruse.backend.db.repositories.usage_repo import UsageRepository
            async with factory() as session:
                repo = UsageRepository(session)
                for user_id, (count, max_req) in snapshot.items():
                    await repo.sync_from_memory(user_id, count, max_req)
                await session.commit()
            logger.debug("Rate limiter: flushed %d counters to DB", len(snapshot))
        except Exception:
            logger.warning("Rate limiter: DB flush error", exc_info=True)

    async def seed_all_from_db(self) -> None:
        """Load existing counters from DB on startup for crash recovery."""
        from apps.cruse.backend.db.engine import get_session_factory

        factory = get_session_factory()
        if factory is None:
            return

        try:
            from apps.cruse.backend.db.models import DailyUsage
            from sqlalchemy import select
            from datetime import date

            async with factory() as session:
                today = datetime.now(timezone.utc).date()
                result = await session.execute(
                    select(DailyUsage).where(DailyUsage.usage_date == today)
                )
                rows = result.scalars().all()
                with self._lock:
                    for row in rows:
                        self._counters[row.user_clerk_id] = _UserCounter(
                            count=row.request_count,
                            window_start=datetime.combine(row.usage_date, datetime.min.time(), tzinfo=timezone.utc),
                            max_requests=row.max_requests,
                        )
                logger.info("Rate limiter: seeded %d counters from DB", len(rows))
        except Exception:
            logger.warning("Rate limiter: DB seed failed, starting fresh", exc_info=True)


# Singleton instance
rate_limiter = RateLimiter()
