"""Create the report schema exactly once, even when several workers boot together.

``CREATE INDEX IF NOT EXISTS`` and ``ALTER TABLE ... ADD COLUMN IF NOT EXISTS``
are not atomic across processes. With more than one report worker starting at
container boot, two of them can hit the same catalog row and one dies with a
``pg_class`` unique violation. An advisory lock serializes the attempt; a worker
that cannot take it simply skips, because the holder is doing the same work.
"""
import logging

from backend_operator.ai_workbench_repository import ensure_ai_workbench_schema
from database import get_db

SCHEMA_LOCK_KEY = 71940330
LOG = logging.getLogger(__name__)


def ensure_report_schema():
    """Return True when this process applied the schema, False when it skipped."""
    conn = get_db()
    try:
        locked = conn.execute(
            "SELECT pg_try_advisory_lock(%s) AS locked", (SCHEMA_LOCK_KEY,)).fetchone()["locked"]
        conn.commit()
        if not locked:
            LOG.info("report schema is being prepared by another process; skipping")
            return False
        try:
            ensure_ai_workbench_schema(conn)
            conn.commit()
            return True
        finally:
            conn.execute("SELECT pg_advisory_unlock(%s)", (SCHEMA_LOCK_KEY,))
            conn.commit()
    finally:
        conn.close()
