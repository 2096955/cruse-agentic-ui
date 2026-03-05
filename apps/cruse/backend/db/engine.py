"""Database engine setup with SQLAlchemy async support.

Supports both SQLite (development) and PostgreSQL (production).
Configuration via CRUSE_DATABASE_URL environment variable.
"""

import logging
import os
import ssl
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from apps.cruse.backend.db.base import Base

logger = logging.getLogger(__name__)

# Module-level state
_engine = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def _get_database_url() -> str:
    """Read the database URL from environment. No hardcoded credentials."""
    return os.environ.get(
        "CRUSE_DATABASE_URL",
        "sqlite+aiosqlite:///./cruse.db",
    )


def _build_engine_kwargs(url: str) -> dict:
    """Build engine kwargs based on the database dialect."""
    kwargs = {"echo": False}

    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
        kwargs["poolclass"] = StaticPool
    elif url.startswith("postgresql"):
        kwargs["pool_pre_ping"] = True
        kwargs["pool_size"] = int(os.environ.get("CRUSE_DB_POOL_SIZE", "5"))
        kwargs["max_overflow"] = int(os.environ.get("CRUSE_DB_MAX_OVERFLOW", "10"))

        # SSL/TLS configuration
        ssl_mode = os.environ.get("CRUSE_DB_SSL", "false").lower()
        if ssl_mode in ("true", "require", "verify-full"):
            ssl_ctx = ssl.create_default_context()
            if ssl_mode == "require":
                ssl_ctx.check_hostname = False
                ssl_ctx.verify_mode = ssl.CERT_NONE
            kwargs["connect_args"] = {"ssl": ssl_ctx}

    return kwargs


async def init_db():
    """Initialize the database engine and session factory.

    For SQLite: creates tables via metadata.create_all.
    For PostgreSQL: logs a reminder to use Alembic migrations.
    """
    global _engine, _session_factory

    url = _get_database_url()
    # Log URL without credentials
    safe_url = url.split("@")[-1] if "@" in url else url
    logger.info("Initializing database: %s", safe_url)

    _engine = create_async_engine(url, **_build_engine_kwargs(url))

    _session_factory = async_sessionmaker(
        _engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )

    if url.startswith("sqlite"):
        # Auto-create tables for SQLite (dev convenience)
        async with _engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        logger.info("SQLite tables created via metadata.create_all.")
    else:
        logger.info(
            "PostgreSQL detected. Use 'alembic upgrade head' for schema management."
        )

    logger.info("Database initialized successfully.")


async def dispose_db():
    """Dispose of the database engine and release connections."""
    global _engine, _session_factory
    if _engine is not None:
        await _engine.dispose()
        logger.info("Database engine disposed.")
    _engine = None
    _session_factory = None


def get_session_factory() -> async_sessionmaker[AsyncSession] | None:
    """Return the session factory, or None if DB is not initialized."""
    return _session_factory


def get_dialect_name() -> str:
    """Return the dialect name of the current engine ('sqlite' or 'postgresql')."""
    if _engine is None:
        return "postgresql"
    return _engine.dialect.name


@asynccontextmanager
async def get_session():
    """Async context manager that provides a database session.

    Usage:
        async with get_session() as session:
            repo = UserRepository(session)
            user = await repo.get(user_id)

    Auto-commits on clean exit, rolls back on exception.
    """
    if _session_factory is None:
        raise RuntimeError(
            "Database not initialized. Call init_db() first."
        )

    async with _session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def ensure_user(clerk_id: str, email: str | None = None, display_name: str | None = None) -> None:
    """Ensure a User row exists for the given clerk_id. No-op if DB unavailable."""
    if _session_factory is None:
        return
    try:
        from apps.cruse.backend.db.repositories.user_repo import UserRepository
        async with _session_factory() as session:
            repo = UserRepository(session)
            await repo.upsert(clerk_id, email, display_name)
            await session.commit()
    except Exception:
        logger.warning("ensure_user failed for %s", clerk_id, exc_info=True)
