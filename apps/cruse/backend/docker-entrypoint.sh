#!/bin/bash
set -e

# Run Alembic migrations for PostgreSQL databases.
# Migration failure is non-fatal: the app starts anyway in degraded mode.
if [ -n "$CRUSE_DATABASE_URL" ] && [[ "$CRUSE_DATABASE_URL" == postgres* ]]; then
    echo "Running Alembic migrations..."
    cd /app
    python -m alembic -c apps/cruse/backend/db/alembic.ini upgrade head || {
        echo "WARNING: Alembic migration failed. Starting app in degraded mode."
    }
fi

exec "$@"
