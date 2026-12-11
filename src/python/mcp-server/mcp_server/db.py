"""Connection pool and schema migrations of the knowledge database."""

import os
import re

from psycopg_pool import ConnectionPool

from .audit import log

MIGRATIONS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "migrations")
MIGRATION_LOCK = 72_000_001  # advisory lock: one migration run at a time


def create_pool(conninfo, size=5):
    pool = ConnectionPool(kwargs=conninfo, min_size=1, max_size=size, open=False, name="knowledge")
    pool.open(wait=True, timeout=60)
    return pool


def migrate(pool, folder=MIGRATIONS):
    """Applies the V<n>__<name>.sql files not applied yet, each in one transaction, in version order."""
    files = sorted((int(m.group(1)), name) for name in os.listdir(folder) for m in [re.match(r"V(\d+)__.+\.sql$", name)] if m)
    with pool.connection() as conn:
        with conn.transaction():
            conn.execute("SELECT pg_advisory_xact_lock(%s)", (MIGRATION_LOCK,))
            conn.execute("CREATE TABLE IF NOT EXISTS schema_version (version integer PRIMARY KEY, name text NOT NULL, applied_at timestamptz NOT NULL DEFAULT now())")
            applied = {row[0] for row in conn.execute("SELECT version FROM schema_version")}
            for version, name in files:
                if version in applied:
                    continue
                with open(os.path.join(folder, name), encoding="utf-8") as f:
                    conn.execute(f.read())
                conn.execute("INSERT INTO schema_version (version, name) VALUES (%s, %s)", (version, name))
                log("info", "database migration applied", migration=name)
