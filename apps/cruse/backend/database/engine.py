"""Database engine setup with SQLAlchemy async support."""

import os
import logging

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from apps.cruse.backend.database.models import Base

logger = logging.getLogger(__name__)

# Default to SQLite for development, PostgreSQL for production
DATABASE_URL = os.environ.get(
    "CRUSE_DATABASE_URL",
    "sqlite+aiosqlite:///./cruse.db",
)

# SQLite needs special args for async support
_connect_args = {}
_poolclass = None
if DATABASE_URL.startswith("sqlite"):
    _connect_args = {"check_same_thread": False}
    _poolclass = StaticPool

engine = create_async_engine(
    DATABASE_URL,
    echo=False,
    connect_args=_connect_args,
    poolclass=_poolclass,
)

AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def init_db():
    """Create all database tables."""
    logger.info("Initializing database at %s", DATABASE_URL.split("@")[-1] if "@" in DATABASE_URL else DATABASE_URL)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    logger.info("Database initialized successfully.")


async def get_db_session():
    """Dependency that provides an async database session."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
