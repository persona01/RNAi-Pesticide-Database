"""Owner-scoped PostgreSQL storage for workspaces and immutable report inputs.

Runtime methods never create tables. Deployments explicitly run the maintenance
migration. The injected connection factory must return a fresh connection with
execute/commit/rollback/close and mapping rows, like database.get_db(). Each
method owns that connection and its transaction; no connection spans an SSE run.
"""
from __future__ import annotations

from collections.abc import Mapping
from contextlib import contextmanager
from datetime import date, datetime, timezone
import json
from uuid import UUID, uuid4


class RepositoryConflict(RuntimeError):
    """An accessible workspace revision or report state has changed."""


MAX_REPORT_DEADLINE_SECONDS = 600
_WORKSPACE_SUMMARY = "id, title, revision, created_at, updated_at"
_REPORT_SUMMARY = "r.id, r.workspace_id, r.status, r.created_at, r.started_at, r.finished_at, r.deadline_at, r.error_json"
_TERMINAL_STATUSES = frozenset({"completed", "failed", "cancelled", "interrupted"})


# CREATE TABLE IF NOT EXISTS leaves an already existing table untouched, so a
# table created before `revision` existed keeps rejecting every save: the API
# requires expected_revision >= 1 while such a table reports no revision at
# all. Converge that drift in place, and leave the other columns alone because
# their constraints are enforced by application writes.
_AI_WORKSPACE_COLUMN_REPAIRS = (
    """ALTER TABLE ai_workspaces
        ADD COLUMN IF NOT EXISTS revision BIGINT NOT NULL DEFAULT 1 CHECK (revision >= 1)""",
)

# Reports run as a background job: the HTTP request only queues one
# (`run_requested_at`), the worker claims it, publishes `stage`/`heartbeat_at`,
# and a cancellation request is a column so it survives a dropped connection.
_AI_REPORT_COLUMN_REPAIRS = (
    "ALTER TABLE ai_analysis_reports ADD COLUMN IF NOT EXISTS run_requested_at TIMESTAMPTZ",
    "ALTER TABLE ai_analysis_reports ADD COLUMN IF NOT EXISTS cancel_requested BOOLEAN NOT NULL DEFAULT FALSE",
    "ALTER TABLE ai_analysis_reports ADD COLUMN IF NOT EXISTS stage TEXT",
    "ALTER TABLE ai_analysis_reports ADD COLUMN IF NOT EXISTS stage_detail TEXT",
    "ALTER TABLE ai_analysis_reports ADD COLUMN IF NOT EXISTS heartbeat_at TIMESTAMPTZ",
    "ALTER TABLE ai_analysis_reports ADD COLUMN IF NOT EXISTS worker_id TEXT",
)


def ensure_ai_workbench_schema(conn):
    """Apply the additive schema, without committing; migration/test use only.

    Idempotent on a fresh database, on a database that already has this schema,
    and on one whose workspace table predates `revision`.
    """
    conn.execute("""CREATE TABLE IF NOT EXISTS ai_workspaces (
        id UUID PRIMARY KEY,
        owner_session_id TEXT NOT NULL CHECK (length(trim(owner_session_id)) > 0),
        title TEXT NOT NULL,
        revision BIGINT NOT NULL DEFAULT 1 CHECK (revision >= 1),
        state_json JSONB NOT NULL CHECK (jsonb_typeof(state_json) = 'object'),
        created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
    )""")
    for statement in _AI_WORKSPACE_COLUMN_REPAIRS:
        conn.execute(statement)
    conn.execute("""CREATE INDEX IF NOT EXISTS ai_workspaces_owner_updated
        ON ai_workspaces(owner_session_id, updated_at DESC, id DESC)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS ai_analysis_reports (
        id UUID PRIMARY KEY,
        workspace_id UUID NOT NULL REFERENCES ai_workspaces(id) ON DELETE CASCADE,
        status TEXT NOT NULL DEFAULT 'pending'
            CHECK (status IN ('pending', 'running', 'completed', 'failed', 'cancelled', 'interrupted')),
        input_snapshot_json JSONB NOT NULL CHECK (jsonb_typeof(input_snapshot_json) = 'object'),
        result_json JSONB,
        error_json JSONB,
        created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
        started_at TIMESTAMPTZ,
        finished_at TIMESTAMPTZ,
        deadline_at TIMESTAMPTZ,
        CHECK (status <> 'running' OR
            (started_at IS NOT NULL AND deadline_at IS NOT NULL AND finished_at IS NULL)),
        CHECK (status NOT IN ('completed', 'failed', 'cancelled', 'interrupted') OR finished_at IS NOT NULL)
    )""")
    for statement in _AI_REPORT_COLUMN_REPAIRS:
        conn.execute(statement)
    conn.execute("""CREATE INDEX IF NOT EXISTS ai_analysis_reports_workspace_created
        ON ai_analysis_reports(workspace_id, created_at DESC, id DESC)""")
    conn.execute("""CREATE UNIQUE INDEX IF NOT EXISTS ai_analysis_reports_one_running
        ON ai_analysis_reports(workspace_id) WHERE status = 'running'""")
    conn.execute("""CREATE INDEX IF NOT EXISTS ai_analysis_reports_queue
        ON ai_analysis_reports(run_requested_at)
        WHERE status = 'pending' AND run_requested_at IS NOT NULL""")
    conn.execute("""CREATE INDEX IF NOT EXISTS ai_analysis_reports_live
        ON ai_analysis_reports(heartbeat_at) WHERE status = 'running'""")
    conn.execute("""CREATE TABLE IF NOT EXISTS ai_network_analyses (
        report_id UUID NOT NULL REFERENCES ai_analysis_reports(id) ON DELETE CASCADE,
        content_hash TEXT NOT NULL,
        result_json JSONB NOT NULL CHECK (jsonb_typeof(result_json) = 'object'),
        created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
        PRIMARY KEY (report_id, content_hash)
    )""")
    # Liveness proof for the report workers. A report row cannot answer "is any
    # consumer alive": an orphan `running` row looks the same as a busy worker.
    # Each worker refreshes its own row, so the sweeper can tell a restarting
    # deploy from a dead one.
    conn.execute("""CREATE TABLE IF NOT EXISTS ai_report_worker_heartbeat (
        worker_id TEXT PRIMARY KEY,
        seen_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
    )""")


def _json_object(value):
    if not isinstance(value, Mapping):
        raise ValueError("Expected a JSON object")
    return json.dumps(dict(value), ensure_ascii=False, allow_nan=False)


def _row(row):
    if row is None:
        return None
    result = dict(row)
    # The anonymous session token is an access capability, not response data.
    result.pop("owner_session_id", None)
    for stored, public in (("state_json", "state"), ("input_snapshot_json", "input_snapshot"),
                           ("result_json", "report"), ("error_json", "error")):
        if stored in result:
            value = result.pop(stored)
            result[public] = json.loads(value) if isinstance(value, str) else value
    for key, value in result.items():
        if isinstance(value, (datetime, date)):
            result[key] = value.isoformat()
        elif isinstance(value, UUID) or (key in {"id", "workspace_id"} and value is not None):
            result[key] = str(value)
    return result


def _uuid(value):
    try:
        return str(UUID(str(value)))
    except (ValueError, TypeError, AttributeError):
        return None


def _owner(owner):
    if not isinstance(owner, str) or not owner.strip():
        raise ValueError("owner is required")
    return owner


def _deadline_reached(value):
    """True when a running report's stored deadline has passed.

    The UPDATE that follows is still guarded by ``clock_timestamp()`` in SQL, so
    a fast application clock can cost one extra query but never an early
    interruption.
    """
    if not isinstance(value, datetime):
        return False
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value <= datetime.now(timezone.utc)


class WorkbenchRepository:
    def __init__(self, conn_factory=None):
        self._conn_factory = conn_factory

    def network_analysis(self, owner, workspace_id, report_id, digest, result=None):
        owner, workspace_id, report_id = _owner(owner), _uuid(workspace_id), _uuid(report_id)
        if workspace_id is None or report_id is None:
            return None
        with self._connection() as conn:
            current = self._report(conn, owner, workspace_id, report_id)
            if current is None or current["status"] != "completed":
                return None
            if result is not None:
                conn.execute("""INSERT INTO ai_network_analyses (report_id, content_hash, result_json)
                    VALUES (%s, %s, %s::jsonb) ON CONFLICT (report_id, content_hash) DO NOTHING""",
                    (report_id, digest, _json_object(result)))
            row = conn.execute("SELECT result_json FROM ai_network_analyses WHERE report_id=%s AND content_hash=%s",
                               (report_id, digest)).fetchone()
            if row is None:
                return None
            value = row["result_json"]
            return json.loads(value) if isinstance(value, str) else value

    @contextmanager
    def _connection(self):
        if self._conn_factory is None:
            from database import get_db
            conn = get_db()
        else:
            conn = self._conn_factory()
        try:
            yield conn
            conn.commit()
        except Exception as exc:
            conn.rollback()
            if (getattr(exc, "sqlstate", None) == "23505" and
                    getattr(getattr(exc, "diag", None), "constraint_name", None) ==
                    "ai_analysis_reports_one_running"):
                raise RepositoryConflict("A report is already running in this workspace") from exc
            raise
        finally:
            conn.close()

    @staticmethod
    def _workspace(conn, owner, workspace_id, *, lock=False):
        return conn.execute(
            "SELECT * FROM ai_workspaces WHERE owner_session_id = %s AND id = %s" +
            (" FOR UPDATE" if lock else ""), (owner, workspace_id),
        ).fetchone()

    @staticmethod
    def _report(conn, owner, workspace_id, report_id):
        return conn.execute("""SELECT r.* FROM ai_analysis_reports r
            JOIN ai_workspaces w ON w.id = r.workspace_id
            WHERE w.owner_session_id = %s AND w.id = %s AND r.id = %s""",
            (owner, workspace_id, report_id)).fetchone()

    @staticmethod
    def _expire_reports(conn, owner, workspace_id, report_id=None):
        query = """UPDATE ai_analysis_reports AS r
            SET status = 'interrupted', finished_at = clock_timestamp(),
                error_json = '{"code":"deadline_exceeded","message":"Report execution deadline exceeded"}'::jsonb
            FROM ai_workspaces w
            WHERE w.id = r.workspace_id AND w.owner_session_id = %s AND w.id = %s
                AND r.status = 'running' AND r.deadline_at <= clock_timestamp()"""
        params = (owner, workspace_id)
        if report_id is not None:
            query += " AND r.id = %s"
            params += (report_id,)
        conn.execute(query, params)

    def create_workspace(self, owner, title, state):
        owner = _owner(owner)
        encoded = _json_object(state)
        with self._connection() as conn:
            return _row(conn.execute("""INSERT INTO ai_workspaces
                (id, owner_session_id, title, state_json) VALUES (%s, %s, %s, %s::jsonb)
                RETURNING *""", (str(uuid4()), owner, title, encoded)).fetchone())

    def list_workspaces(self, owner, limit=20, offset=0):
        """Return paginated summaries (without material state)."""
        owner = _owner(owner)
        if type(limit) is not int or not 1 <= limit <= 100 or type(offset) is not int or offset < 0:
            raise ValueError("limit must be 1..100 and offset must be nonnegative")
        with self._connection() as conn:
            return [_row(row) for row in conn.execute(
                f"SELECT {_WORKSPACE_SUMMARY} FROM ai_workspaces WHERE owner_session_id = %s "
                "ORDER BY updated_at DESC, id DESC LIMIT %s OFFSET %s",
                (owner, limit, offset)).fetchall()]

    def get_workspace(self, owner, workspace_id):
        owner, workspace_id = _owner(owner), _uuid(workspace_id)
        if workspace_id is None:
            return None
        with self._connection() as conn:
            return _row(self._workspace(conn, owner, workspace_id))

    def update_workspace(self, owner, workspace_id, expected_revision, title, state):
        owner, workspace_id = _owner(owner), _uuid(workspace_id)
        if workspace_id is None:
            return None
        with self._connection() as conn:
            current = self._workspace(conn, owner, workspace_id, lock=True)
            if current is None:
                return None
            if type(expected_revision) is not int or current["revision"] != expected_revision:
                raise RepositoryConflict("Workspace revision has changed")
            row = conn.execute("""UPDATE ai_workspaces
                SET title = %s, state_json = %s::jsonb, revision = revision + 1,
                    updated_at = clock_timestamp()
                WHERE owner_session_id = %s AND id = %s AND revision = %s RETURNING *""",
                (title, _json_object(state), owner, workspace_id, expected_revision)).fetchone()
            if row is None:
                raise RepositoryConflict("Workspace revision has changed")
            return _row(row)

    def create_report(self, owner, workspace_id, expected_revision, snapshot):
        """Freeze service-validated bounded input against the locked saved revision."""
        owner, workspace_id = _owner(owner), _uuid(workspace_id)
        if workspace_id is None:
            return None
        with self._connection() as conn:
            current = self._workspace(conn, owner, workspace_id, lock=True)
            if current is None:
                return None
            encoded = _json_object(snapshot)
            snapshot_value = json.loads(encoded)
            snapshot_revision = snapshot_value.get("revision")
            if (type(expected_revision) is not int or type(snapshot_revision) is not int or
                    current["revision"] != expected_revision or snapshot_revision != expected_revision):
                raise RepositoryConflict("Snapshot must match the saved workspace revision")
            report_id = _uuid(snapshot_value.get("report_id"))
            if report_id is None or snapshot_value.get("workspace_id") != workspace_id:
                raise ValueError("Snapshot must identify its report and workspace")
            row = conn.execute("""INSERT INTO ai_analysis_reports
                (id, workspace_id, input_snapshot_json)
                SELECT %s, w.id, %s::jsonb FROM ai_workspaces w
                WHERE w.owner_session_id = %s AND w.id = %s AND w.revision = %s RETURNING *""",
                (report_id, encoded, owner, workspace_id, expected_revision)).fetchone()
            if row is None:
                raise RepositoryConflict("Workspace revision has changed")
            return _row(row)

    def get_report(self, owner, workspace_id, report_id):
        owner, workspace_id, report_id = _owner(owner), _uuid(workspace_id), _uuid(report_id)
        if workspace_id is None or report_id is None:
            return None
        with self._connection() as conn:
            # Polling hits this every couple of seconds: keep the read lock-free
            # and write only when the row in hand is an overdue run.
            if self._workspace(conn, owner, workspace_id) is None:
                return None
            row = self._report(conn, owner, workspace_id, report_id)
            if row is not None and row["status"] == "running" and _deadline_reached(row["deadline_at"]):
                self._expire_reports(conn, owner, workspace_id, report_id)
                row = self._report(conn, owner, workspace_id, report_id)
            return _row(row)

    def list_reports(self, owner, workspace_id):
        """Return newest-first summaries, or None for an inaccessible workspace."""
        owner, workspace_id = _owner(owner), _uuid(workspace_id)
        if workspace_id is None:
            return None
        with self._connection() as conn:
            if self._workspace(conn, owner, workspace_id) is None:
                return None
            self._expire_reports(conn, owner, workspace_id)
            return [_row(row) for row in conn.execute(
                f"SELECT {_REPORT_SUMMARY} FROM ai_analysis_reports r "
                "JOIN ai_workspaces w ON w.id = r.workspace_id "
                "WHERE w.owner_session_id = %s AND w.id = %s ORDER BY r.created_at DESC, r.id DESC",
                (owner, workspace_id)).fetchall()]

    def start_report(self, owner, workspace_id, report_id, deadline_seconds=600):
        owner, workspace_id, report_id = _owner(owner), _uuid(workspace_id), _uuid(report_id)
        if workspace_id is None or report_id is None:
            return None
        if type(deadline_seconds) is not int or not 1 <= deadline_seconds <= MAX_REPORT_DEADLINE_SECONDS:
            raise ValueError(f"deadline_seconds must be 1..{MAX_REPORT_DEADLINE_SECONDS}")
        conflict = None
        with self._connection() as conn:
            if self._workspace(conn, owner, workspace_id, lock=True) is None:
                return None
            self._expire_reports(conn, owner, workspace_id)
            current = self._report(conn, owner, workspace_id, report_id)
            if current is None:
                return None
            if current["status"] != "pending":
                conflict = "Only a pending report can be started"
            elif conn.execute("""SELECT r.id FROM ai_analysis_reports r
                JOIN ai_workspaces w ON w.id = r.workspace_id
                WHERE w.owner_session_id = %s AND w.id = %s AND r.status = 'running'""",
                (owner, workspace_id)).fetchone() is not None:
                conflict = "A report is already running in this workspace"
            else:
                row = conn.execute("""UPDATE ai_analysis_reports AS r
                    SET status = 'running', started_at = statement_timestamp(),
                        deadline_at = statement_timestamp() + (%s * INTERVAL '1 second')
                    FROM ai_workspaces w
                    WHERE w.id = r.workspace_id AND w.owner_session_id = %s AND w.id = %s
                        AND r.id = %s AND r.status = 'pending' RETURNING r.*""",
                    (deadline_seconds, owner, workspace_id, report_id)).fetchone()
                if row is not None:
                    return _row(row)
                conflict = "Report state has changed"
        # Commit deadline recovery even when the requested transition conflicts.
        raise RepositoryConflict(conflict)

    def request_run(self, owner, workspace_id, report_id):
        """Queue one pending report for the background worker.

        Idempotent: asking again for a queued or already running report returns
        the current row instead of starting a second run.
        """
        owner, workspace_id, report_id = _owner(owner), _uuid(workspace_id), _uuid(report_id)
        if workspace_id is None or report_id is None:
            return None
        with self._connection() as conn:
            if self._workspace(conn, owner, workspace_id, lock=True) is None:
                return None
            self._expire_reports(conn, owner, workspace_id, report_id)
            current = self._report(conn, owner, workspace_id, report_id)
            if current is None:
                return None
            if current["status"] == "running":
                return _row(current)
            if current["status"] != "pending":
                raise RepositoryConflict("Only a pending report can be run")
            row = conn.execute("""UPDATE ai_analysis_reports AS r
                SET run_requested_at = COALESCE(r.run_requested_at, clock_timestamp())
                FROM ai_workspaces w
                WHERE w.id = r.workspace_id AND w.owner_session_id = %s AND w.id = %s
                    AND r.id = %s AND r.status = 'pending' RETURNING r.*""",
                (owner, workspace_id, report_id)).fetchone()
            if row is None:
                raise RepositoryConflict("Report state has changed")
            result = _row(row)
            result["queue_position"] = self._queue_position(conn, report_id)
            return result

    @staticmethod
    def _queue_position(conn, report_id):
        row = conn.execute("""SELECT count(*) AS ahead FROM ai_analysis_reports q
            WHERE q.status = 'pending' AND q.run_requested_at IS NOT NULL
                AND q.run_requested_at < (SELECT r.run_requested_at
                    FROM ai_analysis_reports r WHERE r.id = %s)""",
            (report_id,)).fetchone()
        return int((row or {}).get("ahead") or 0) + 1

    def request_cancel(self, owner, workspace_id, report_id):
        """Cancel a queued report now, or ask a running one to stop.

        A running report keeps its row until the worker observes the flag, so
        a dropped connection can never leave a half-cancelled report.
        """
        owner, workspace_id, report_id = _owner(owner), _uuid(workspace_id), _uuid(report_id)
        if workspace_id is None or report_id is None:
            return None
        with self._connection() as conn:
            if self._workspace(conn, owner, workspace_id, lock=True) is None:
                return None
            self._expire_reports(conn, owner, workspace_id, report_id)
            current = self._report(conn, owner, workspace_id, report_id)
            if current is None:
                return None
            status = current["status"]
            if status == "pending":
                row = conn.execute("""UPDATE ai_analysis_reports AS r
                    SET status = 'cancelled', finished_at = clock_timestamp(),
                        run_requested_at = NULL,
                        error_json = '{"code":"cancelled","message":"Report cancelled before it started"}'::jsonb
                    FROM ai_workspaces w
                    WHERE w.id = r.workspace_id AND w.owner_session_id = %s AND w.id = %s
                        AND r.id = %s AND r.status = 'pending' RETURNING r.*""",
                    (owner, workspace_id, report_id)).fetchone()
                return _row(row) if row is not None else None
            if status == "running":
                row = conn.execute("""UPDATE ai_analysis_reports AS r
                    SET cancel_requested = TRUE
                    FROM ai_workspaces w
                    WHERE w.id = r.workspace_id AND w.owner_session_id = %s AND w.id = %s
                        AND r.id = %s AND r.status = 'running' RETURNING r.*""",
                    (owner, workspace_id, report_id)).fetchone()
                return _row(row) if row is not None else None
            return _row(current)

    def claim_next_report(self, worker_id, deadline_seconds=600):
        """Atomically take one queued report; the deadline starts at claim time."""
        if not isinstance(worker_id, str) or not worker_id.strip():
            raise ValueError("worker_id is required")
        if type(deadline_seconds) is not int or not 1 <= deadline_seconds <= MAX_REPORT_DEADLINE_SECONDS:
            raise ValueError(f"deadline_seconds must be 1..{MAX_REPORT_DEADLINE_SECONDS}")
        worker_id = worker_id.strip()
        with self._connection() as conn:
            # Locking the workspace row serializes claims per workspace, so the
            # one-running unique index cannot be hit by two workers at once.
            candidate = conn.execute("""SELECT r.id, w.owner_session_id
                FROM ai_analysis_reports r
                JOIN ai_workspaces w ON w.id = r.workspace_id
                WHERE r.status = 'pending' AND r.run_requested_at IS NOT NULL
                    AND NOT EXISTS (SELECT 1 FROM ai_analysis_reports x
                        WHERE x.workspace_id = r.workspace_id AND x.status = 'running')
                ORDER BY r.run_requested_at, r.created_at
                LIMIT 1
                FOR UPDATE OF r, w SKIP LOCKED""").fetchone()
            if candidate is None:
                return None
            updated = conn.execute("""UPDATE ai_analysis_reports AS r
                SET status = 'running', started_at = statement_timestamp(),
                    deadline_at = statement_timestamp() + (%s * INTERVAL '1 second'),
                    heartbeat_at = statement_timestamp(), worker_id = %s,
                    stage = 'starting', stage_detail = '', cancel_requested = FALSE
                WHERE r.id = %s AND r.status = 'pending' RETURNING r.*""",
                (deadline_seconds, worker_id, candidate["id"])).fetchone()
            if updated is None:
                return None
            result = _row(updated)
            result["owner_session_id"] = candidate["owner_session_id"]
            return result

    def update_progress(self, report_id, *, stage=None, detail=None, worker_id=None):
        """Refresh the heartbeat and, when given, the visible stage."""
        report_id = _uuid(report_id)
        if report_id is None:
            return False
        with self._connection() as conn:
            row = conn.execute("""UPDATE ai_analysis_reports
                SET heartbeat_at = clock_timestamp(),
                    stage = COALESCE(%s, stage),
                    stage_detail = COALESCE(%s, stage_detail),
                    worker_id = COALESCE(%s, worker_id)
                WHERE id = %s AND status = 'running' RETURNING id""",
                (stage, detail, worker_id, report_id)).fetchone()
            return row is not None

    def cancel_requested(self, report_id):
        report_id = _uuid(report_id)
        if report_id is None:
            return False
        with self._connection() as conn:
            row = conn.execute(
                "SELECT cancel_requested FROM ai_analysis_reports WHERE id = %s", (report_id,)).fetchone()
            return bool(row and row["cancel_requested"])

    def expire_stale_runs(self, heartbeat_timeout_seconds=90):
        """Mark runs whose worker stopped heartbeating as interrupted."""
        timeout = max(1, int(heartbeat_timeout_seconds))
        with self._connection() as conn:
            conn.execute("""UPDATE ai_analysis_reports
                SET status = 'interrupted', finished_at = clock_timestamp(),
                    error_json = '{"code":"heartbeat_lost","message":"Report worker stopped responding"}'::jsonb
                WHERE status = 'running'
                    AND COALESCE(heartbeat_at, started_at)
                        < clock_timestamp() - (%s * INTERVAL '1 second')""", (timeout,))

    # --- worker liveness and queue supervision ------------------------------

    def touch_worker_heartbeat(self, worker_id):
        if not isinstance(worker_id, str) or not worker_id.strip():
            raise ValueError("worker_id is required")
        with self._connection() as conn:
            conn.execute("""INSERT INTO ai_report_worker_heartbeat (worker_id, seen_at)
                VALUES (%s, clock_timestamp())
                ON CONFLICT (worker_id) DO UPDATE SET seen_at = clock_timestamp()""",
                (worker_id.strip(),))

    def active_workers(self, window_seconds=120):
        window = max(1, int(window_seconds))
        with self._connection() as conn:
            rows = conn.execute("""SELECT worker_id FROM ai_report_worker_heartbeat
                WHERE seen_at > clock_timestamp() - (%s * INTERVAL '1 second')
                ORDER BY worker_id""", (window,)).fetchall() or []
            return [row["worker_id"] for row in rows]

    def expire_orphan_runs(self, window_seconds=120, heartbeat_seconds=90):
        """Interrupt runs whose owning worker is gone.

        A live worker is proven by its heartbeat row, not by the report row: a
        worker that is still computing refreshes both, while one that died
        leaves the report `running` with nothing behind it.
        """
        window = max(1, int(window_seconds))
        beat = max(1, int(heartbeat_seconds))
        with self._connection() as conn:
            rows = conn.execute("""UPDATE ai_analysis_reports
                SET status = 'interrupted', finished_at = clock_timestamp(),
                    error_json = '{"code":"worker_lost","message":"The report worker stopped responding"}'::jsonb
                WHERE status = 'running'
                    AND (worker_id IS NULL OR worker_id NOT IN (
                        SELECT worker_id FROM ai_report_worker_heartbeat
                        WHERE seen_at > clock_timestamp() - (%s * INTERVAL '1 second')))
                    AND COALESCE(heartbeat_at, started_at)
                        < clock_timestamp() - (%s * INTERVAL '1 second')
                RETURNING id""", (window, beat)).fetchall() or []
            return len(rows)

    def expire_queued_without_worker(self, queue_seconds=300, window_seconds=120):
        """Fail queued reports only when no worker has been seen for a while.

        Queue age alone is not a failure: a report may legitimately wait behind
        a long run. The decisive signal is that nobody is heartbeating at all.
        """
        queue = max(1, int(queue_seconds))
        window = max(1, int(window_seconds))
        with self._connection() as conn:
            rows = conn.execute("""UPDATE ai_analysis_reports
                SET status = 'failed', finished_at = clock_timestamp(),
                    error_json = json_build_object(
                        'code', 'no_worker',
                        'message', 'No report worker was running when this report was queued',
                        'waited_seconds', GREATEST(0, FLOOR(EXTRACT(EPOCH FROM
                            (clock_timestamp() - run_requested_at))))::int)::jsonb
                WHERE status = 'pending' AND run_requested_at IS NOT NULL
                    AND run_requested_at < clock_timestamp() - (%s * INTERVAL '1 second')
                    AND NOT EXISTS (SELECT 1 FROM ai_report_worker_heartbeat
                        WHERE seen_at > clock_timestamp() - (%s * INTERVAL '1 second'))
                RETURNING id""", (queue, window)).fetchall() or []
            return len(rows)

    def prune_worker_heartbeats(self, max_age_seconds=86400):
        """Drop heartbeat rows left by long-gone worker processes."""
        age = max(1, int(max_age_seconds))
        with self._connection() as conn:
            rows = conn.execute("""DELETE FROM ai_report_worker_heartbeat
                WHERE seen_at < clock_timestamp() - (%s * INTERVAL '1 second')
                RETURNING worker_id""", (age,)).fetchall() or []
            return len(rows)

    def queue_status(self, window_seconds=120):
        window = max(1, int(window_seconds))
        with self._connection() as conn:
            row = conn.execute("""SELECT
                (SELECT count(*) FROM ai_analysis_reports
                    WHERE status = 'pending' AND run_requested_at IS NOT NULL) AS queued,
                (SELECT count(*) FROM ai_analysis_reports WHERE status = 'running') AS running,
                (SELECT count(*) FROM ai_report_worker_heartbeat
                    WHERE seen_at > clock_timestamp() - (%s * INTERVAL '1 second')) AS workers_alive,
                (SELECT COALESCE(MAX(EXTRACT(EPOCH FROM (clock_timestamp() - run_requested_at))), 0)
                    FROM ai_analysis_reports
                    WHERE status = 'pending' AND run_requested_at IS NOT NULL) AS oldest_queue_seconds""",
                (window,)).fetchone() or {}
            return {
                "workers_alive": int(row.get("workers_alive") or 0),
                "queued": int(row.get("queued") or 0),
                "running": int(row.get("running") or 0),
                "oldest_queue_seconds": int(float(row.get("oldest_queue_seconds") or 0)),
            }

    def finish_report(self, owner, workspace_id, report_id, status, result=None, error=None):
        """Finish a live run; failed/cancelled may also terminate a pending report.

        Every terminal state is immutable, including repeated completions. A late
        writer gets RepositoryConflict and the expired run stays interrupted.
        """
        owner, workspace_id, report_id = _owner(owner), _uuid(workspace_id), _uuid(report_id)
        if workspace_id is None or report_id is None:
            return None
        if status not in _TERMINAL_STATUSES:
            raise ValueError("finish_report requires a terminal status")
        with self._connection() as conn:
            if self._workspace(conn, owner, workspace_id, lock=True) is None:
                return None
            self._expire_reports(conn, owner, workspace_id, report_id)
            current = self._report(conn, owner, workspace_id, report_id)
            if current is None:
                return None
            allowed = current["status"] == "running" or (
                current["status"] == "pending" and status in {"failed", "cancelled"})
            if allowed:
                predicate = "(r.status = 'running' AND r.deadline_at > clock_timestamp())"
                if status in {"failed", "cancelled"}:
                    predicate = f"({predicate} OR r.status = 'pending')"
                row = conn.execute("""UPDATE ai_analysis_reports AS r
                    SET status = %s, result_json = %s::jsonb, error_json = %s::jsonb,
                        finished_at = clock_timestamp()
                    FROM ai_workspaces w
                    WHERE w.id = r.workspace_id AND w.owner_session_id = %s AND w.id = %s
                        AND r.id = %s AND """ + predicate + " RETURNING r.*",
                    (status, _json_object(result) if result is not None else None,
                     _json_object(error) if error is not None else None,
                     owner, workspace_id, report_id)).fetchone()
                if row is not None:
                    return _row(row)
                # The clock can cross the deadline between the read and update.
                self._expire_reports(conn, owner, workspace_id, report_id)
        raise RepositoryConflict("Report is terminal, expired, or has not been started")
