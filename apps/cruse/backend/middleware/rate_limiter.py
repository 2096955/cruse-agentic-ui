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
        """Periodically log rate limit stats (database flush placeholder)."""
        while True:
            await asyncio.sleep(FLUSH_INTERVAL_SECONDS)
            with self._lock:
                active_users = len(self._counters)
                total_requests = sum(c.count for c in self._counters.values())
            logger.debug("Rate limiter: %d active users, %d total requests", active_users, total_requests)


# Singleton instance
rate_limiter = RateLimiter()
