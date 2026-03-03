"""Repository for rate limit operations."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from apps.cruse.backend.database.models import RateLimitRecord


class RateLimitRepo:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_or_create(self, user_id: str, window_seconds: int = 86400, max_requests: int = 50) -> RateLimitRecord:
        now = datetime.now(timezone.utc)
        result = await self.db.execute(
            select(RateLimitRecord).where(
                RateLimitRecord.user_id == user_id,
                RateLimitRecord.window_type == "daily",
            )
        )
        record = result.scalar_one_or_none()

        if record is None:
            record = RateLimitRecord(
                user_id=user_id,
                request_count=0,
                window_start=now,
                max_requests=max_requests,
            )
            self.db.add(record)
            await self.db.flush()
        elif now - record.window_start > timedelta(seconds=window_seconds):
            # Window expired, reset
            record.request_count = 0
            record.window_start = now
            await self.db.flush()

        return record

    async def increment(self, record: RateLimitRecord) -> None:
        record.request_count += 1
        await self.db.flush()

    async def get_remaining(self, user_id: str) -> dict:
        record = await self.get_or_create(user_id)
        remaining = max(0, record.max_requests - record.request_count)
        reset_at = record.window_start + timedelta(days=1)
        return {
            "remaining": remaining,
            "limit": record.max_requests,
            "reset_at": reset_at.isoformat(),
        }
