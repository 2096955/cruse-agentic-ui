"""Alembic migration environment for CRUSE database.

Reads CRUSE_DATABASE_URL from environment and runs migrations
against the target database using async engine.
"""

import asyncio
import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool
from sqlalchemy.ext.asyncio import create_async_engine

# Import the Base metadata so Alembic can auto-detect schema changes
from apps.cruse.backend.db.base import Base

# Ensure all models are imported so Base.metadata is populated
import apps.cruse.backend.db.models  # noqa: F401

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def get_url() -> str:
    """Get the database URL from environment, falling back to alembic.ini."""
    url = os.environ.get("CRUSE_DATABASE_URL")
    if url:
        return url
    # Fall back to alembic.ini (which has a non-functional placeholder)
    ini_url = config.get_main_option("sqlalchemy.url", "")
    if ini_url and not ini_url.startswith("driver://"):
        return ini_url
    raise RuntimeError(
        "CRUSE_DATABASE_URL environment variable is not set. "
        "Set it to your PostgreSQL connection string."
    )


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode (generates SQL scripts)."""
    url = get_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection):
    """Run migrations with a given connection."""
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """Run migrations in 'online' mode using async engine with NullPool."""
    connectable = create_async_engine(
        get_url(),
        poolclass=pool.NullPool,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode."""
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
