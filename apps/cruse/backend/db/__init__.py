# Copyright 2025-2026 Cognizant Technology Solutions Corp, www.cognizant.com.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0

"""Unified database package for CRUSE persistent storage.

Provides SQLAlchemy async engine, ORM models, Alembic migrations,
and repository classes for all database operations.
"""

from apps.cruse.backend.db.engine import (
    dispose_db,
    ensure_user,
    get_dialect_name,
    get_session,
    init_db,
)

__all__ = ["init_db", "dispose_db", "get_session", "get_dialect_name", "ensure_user"]
