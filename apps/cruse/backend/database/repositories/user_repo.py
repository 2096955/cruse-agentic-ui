"""Repository for User operations."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from apps.cruse.backend.database.models import User


class UserRepo:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_or_create(self, user_id: str, email: str | None = None, display_name: str | None = None) -> User:
        result = await self.db.execute(select(User).where(User.id == user_id))
        user = result.scalar_one_or_none()
        if user is None:
            user = User(id=user_id, email=email, display_name=display_name)
            self.db.add(user)
            await self.db.flush()
        return user

    async def get(self, user_id: str) -> User | None:
        result = await self.db.execute(select(User).where(User.id == user_id))
        return result.scalar_one_or_none()

    async def count(self) -> int:
        from sqlalchemy import func
        result = await self.db.execute(select(func.count(User.id)))
        return result.scalar() or 0
