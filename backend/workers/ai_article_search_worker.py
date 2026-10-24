import json
import os
import threading
import time

sys_path_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
import sys

sys.path.append(sys_path_root)

from backend_operator.ai_article_search_db import get_ai_article_search_db
from backend_operator.ai_article_search_db import (
    claim_next_submission,
    get_submission,
    log_submission,
    set_submission_warning,
    update_submission_progress,
)
from backend_operator.ai_reader_checkpoints import (ensure_checkpoint_schema, load_window, save_window, recover_interrupted)
from backend_operator.ai_reader_repository import persist_ai_reader_entities
from backend_operator.fact_graph_repository import persist_fact_graph
from services.fact_graph.compiler import compile_reader_graph
from backend_operator.error_report import write_error_report
from services.ai_article_search_processor import (
    AIArticleSearchProcessor,
    AIReaderProcessOutput,
    TaskCancelledError,
)

IDLE_SLEEP_SECONDS = 3
DEFAULT_WORKER_COUNT = 1
SLOW_REQUEST_MESSAGE = "A paper extraction request has exceeded 90 seconds. The task is still running."
_worker_threads = []
_worker_lock = threading.Lock()


def _diagnostic_summary(internal_result):
    extraction = (internal_result.get("diagnostics") or {}).get("extraction") or {}
    eligibility = extraction.get("eligibility") or {}
    fields = extraction.get("fields") or {}
    records = extraction.get("records") or {}
    gate = extraction.get("gate") or {}

    eligibility_reasons = {}
    for item in [*(eligibility.get("rejected") or []), *(eligibility.get("uncertain") or [])]:
        decision = item.get("eligibility") if isinstance(item, dict) else None
        reason = str((decision or {}).get("reason_code") or "").strip()
        if not reason and isinstance(item, dict):
            reasons = item.get("reasons") or []
            reason = str(reasons[0] if reasons else "").strip()
        if reason:
            eligibility_reasons[reason] = eligibility_reasons.get(reason, 0) + 1

    field_reasons = {}
    for item in fields.get("rejections") or []:
        reason = str(item.get("reason") or "").strip() if isinstance(item, dict) else ""
        if reason:
            field_reasons[reason] = field_reasons.get(reason, 0) + 1

    record_reasons = {}
    for item in records.get("quarantined") or []:
        reason = str(item.get("reason") or "").strip() if isinstance(item, dict) else ""
        if reason:
            record_reasons[reason] = record_reasons.get(reason, 0) + 1

    return {
        "eligibility": {
            "mode": eligibility.get("mode"),
            "input_count": int(eligibility.get("input_count") or 0),
            "accepted_count": int(eligibility.get("accepted_count") or 0),
            "rejected_count": int(eligibility.get("rejected_count") or 0),
            "uncertain_count": int(eligibility.get("uncertain_count") or 0),
            "published_without_judge_count": int(
                eligibility.get("published_without_judge_count") or 0
            ),
            "reason_counts": eligibility_reasons,
        },
        "fields": {
            "rejected_count": int(fields.get("rejected_count") or 0),
            "reason_counts": field_reasons,
        },
        "records": {
            "quarantined_count": int(records.get("quarantined_count") or 0),
            "reason_counts": record_reasons,
        },
        "gate": {
            "hard_count": int(gate.get("hard_count") or 0),
            "soft_count": int(gate.get("soft_count") or 0),
            "allow_count": int(gate.get("allow_count") or 0),
        },
    }


def _persist_result(conn, submission_id, output, source_file, file_path, mime_type, sha256):
    if not isinstance(output, AIReaderProcessOutput):
        raise TypeError("AI Reader worker requires AIReaderProcessOutput")
    # Compile and validate before any result is marked ready for publication.
    internal_result = dict(output.internal_result)
    for version in ("pipeline_version", "policy_version", "prompt_version"):
        internal_result.setdefault(version, output.public_result.get(version) or "")
    graph = compile_reader_graph(internal_result, submission_id=submission_id, document_sha256=sha256)
    public_result = json.loads(json.dumps(output.public_result, ensure_ascii=False))
    public_result.setdefault("document", {})
    public_result["document"]["source_file"] = source_file
    public_result["document"]["sha256"] = sha256
    from services.ai_reader_pipeline.record_labels import label_public_records
    public_result = label_public_records(public_result, refresh=True)
    classification = public_result.get("classification") or {}
    category = str(classification.get("primary_category") or "").lower()
    conn.execute(
        """
        UPDATE downstream_reference_submissions
        SET category = %s,
            is_irrelevant = %s,
            classification_reasoning = %s,
            result_json = %s,
            status = 'done',
            stage = 'completed',
            progress = 100,
            finished_at = NOW(),
            error_code = NULL,
            error_message = NULL,
            result_schema_version = %s,
            pipeline_version = %s,
            policy_version = %s,
            prompt_version = %s,
            updated_at = NOW()
        WHERE id = %s
        """,
        (
            category,
            bool(classification.get("is_irrelevant")),
            classification.get("reasoning"),
            json.dumps(public_result, ensure_ascii=False),
            public_result.get("schema_version"),
            public_result.get("pipeline_version"),
            public_result.get("policy_version"),
            public_result.get("prompt_version"),
            submission_id,
        ),
    )

    conn.execute(
        """
        UPDATE downstream_reference_submissions
        SET source_file = COALESCE(NULLIF(%s, ''), source_file),
            file_path = COALESCE(NULLIF(%s, ''), file_path),
            mime_type = COALESCE(NULLIF(%s, ''), mime_type),
            sha256 = COALESCE(NULLIF(%s, ''), sha256)
        WHERE id = %s
        """,
        (source_file, file_path, mime_type, sha256, submission_id),
    )

    persist_ai_reader_entities(
        conn,
        submission_id=submission_id,
        result=graph["internal_result"],
        policy_version=str(public_result.get("policy_version") or ""),
    )
    log_submission(
        conn,
        submission_id,
        "diagnostics",
        "worker",
        json.dumps(
            _diagnostic_summary(output.internal_result),
            ensure_ascii=False,
            sort_keys=True,
        ),
    )
    persist_fact_graph(conn, graph)


def _update_progress(submission_id, stage, progress, conn=None):
    if conn is None:
        update_submission_progress(submission_id, stage, progress)
        return
    conn.execute(
        """
        UPDATE downstream_reference_submissions
        SET stage = %s,
            progress = %s,
            updated_at = NOW()
        WHERE id = %s
        """,
        (stage, progress, submission_id),
    )


def _set_warning_message(submission_id, message, conn=None):
    if conn is None:
        set_submission_warning(submission_id, message)
        return
    conn.execute(
        """
        UPDATE downstream_reference_submissions
        SET warning_message = %s,
            updated_at = NOW()
        WHERE id = %s
        """,
        (message, submission_id),
    )


def _clear_warning_message(submission_id, conn=None):
    _set_warning_message(submission_id, None, conn)


def _load_submission(submission_id):
    return get_submission(submission_id)


def _is_cancel_requested(submission_id):
    row = _load_submission(submission_id)
    if row is None:
        return True
    return row["status"] == "cancelled" or row["stage"] == "cancelling"


def _mark_cancelled(conn, submission_id, message):
    conn.execute(
        """
        UPDATE downstream_reference_submissions
        SET status = 'cancelled',
            stage = 'cancelled',
            progress = 100,
            finished_at = NOW(),
            error_code = 'cancelled',
            error_message = %s,
            updated_at = NOW()
        WHERE id = %s
        """,
        (message, submission_id),
    )
    log_submission(conn, submission_id, 'cancelled', 'worker', message)


def _handle_failure(conn, submission_row, exc):
    submission_id = submission_row["id"]
    conn.execute("""UPDATE downstream_reference_submissions SET
        status='failed', stage='failed', finished_at=NOW(), error_code='reader_failed',
        error_message=%s, next_retry_at=NULL, warning_message=NULL, updated_at=NOW() WHERE id=%s""",
        (str(exc), submission_id))
    log_submission(conn, submission_id, 'fail', 'worker', f'Failed; completed windows retained: {exc}')


def process_submission(processor, submission_row):
    conn = get_ai_article_search_db()
    try:
        submission_id = submission_row["id"]
        source_file = submission_row["source_file"]
        file_path = submission_row["file_path"]
        mime_type = submission_row["mime_type"]
        sha256 = submission_row["sha256"]

        def report_progress(parsed_pages, total_pages):
            if total_pages > 0:
                current = int((parsed_pages / total_pages) * 100)
                progress = min(60, max(10, current))
                _update_progress(submission_id, f'parsing {parsed_pages}/{total_pages}', progress)

        def report_stage(stage, progress):
            _update_progress(submission_id, stage, progress)

        def report_slow_request(_label):
            _set_warning_message(submission_id, SLOW_REQUEST_MESSAGE)

        def clear_congestion():
            _clear_warning_message(submission_id)

        conn.execute(
            """
            UPDATE downstream_reference_submissions
            SET status = 'processing',
                stage = 'parsing',
                progress = 10,
                updated_at = NOW()
            WHERE id = %s
            """,
            (submission_id,),
        )
        conn.commit()

        log_submission(conn, submission_id, 'start', 'worker', 'AI_article_search extraction started.')
        conn.commit()

        if _is_cancel_requested(submission_id):
            raise TaskCancelledError("Task cancelled by user.")

        output = processor.run_pdf(
            file_path,
            progress_callback=report_progress,
            cancel_callback=lambda: _is_cancel_requested(submission_id),
            stage_callback=report_stage,
            slow_request_callback=report_slow_request,
            clear_warning_callback=clear_congestion,
            document_sha256=sha256,
            load_window_callback=lambda index, signature: load_window(submission_id, index, signature),
            save_window_callback=lambda index, signature, payload: save_window(submission_id, index, signature, payload),
        )
        # Serialize completion with cancel; cancellation cannot later publish success.
        row = conn.execute("SELECT status,stage FROM downstream_reference_submissions WHERE id=%s FOR UPDATE", (submission_id,)).fetchone()
        if row is None or row["stage"] == "cancelling" or row["status"] == "cancelled":
            raise TaskCancelledError("Task cancelled before publication.")
        persistence_started = time.perf_counter()
        _persist_result(conn, submission_id, output, source_file, file_path, mime_type, sha256)
        log_submission(conn, submission_id, 'timings', 'worker', json.dumps({
            **output.internal_result.get('diagnostics', {}).get('timings', {}),
            'persistence_ms': round((time.perf_counter()-persistence_started)*1000,2),
            'windows': output.internal_result.get('diagnostics', {}).get('extraction', {}).get('windows', []),
        }, ensure_ascii=False))
        _clear_warning_message(submission_id, conn)
        log_submission(conn, submission_id, 'done', 'worker', 'AI_article_search extraction completed successfully.')
        conn.commit()
    except TaskCancelledError as exc:
        conn.rollback()
        cancel_conn = get_ai_article_search_db()
        try:
            _clear_warning_message(submission_row["id"], cancel_conn)
            _mark_cancelled(cancel_conn, submission_row["id"], str(exc))
            cancel_conn.commit()
        finally:
            cancel_conn.close()
    except Exception as exc:
        conn.rollback()
        failure_conn = get_ai_article_search_db()
        try:
            _clear_warning_message(submission_row["id"], failure_conn)
            row = failure_conn.execute(
                "SELECT * FROM downstream_reference_submissions WHERE id = %s",
                (submission_row["id"],),
            ).fetchone()
            if row is not None:
                _handle_failure(failure_conn, row, exc)
                failure_conn.commit()
        finally:
            failure_conn.close()
        try:
            write_error_report(
                "AI_article_search",
                exc,
                task_id=submission_row["id"],
                session_id=submission_row.get("session_id"),
                source_file=submission_row.get("source_file"),
                file_path=submission_row.get("file_path"),
                extra={
                    "category": submission_row.get("category"),
                    "stage": submission_row.get("stage"),
                    "status": submission_row.get("status"),
                },
            )
        except Exception:
            pass
        raise
    finally:
        conn.close()


def run_forever(worker_name="AI-article-search-worker"):
    lock_conn = get_ai_article_search_db()
    try:
        locked = lock_conn.execute("SELECT pg_try_advisory_lock(71940327) AS locked").fetchone()["locked"]
        lock_conn.commit()
        if not locked:
            print(f"[{worker_name}] Another Reader worker owns the queue", flush=True)
            return
        ensure_checkpoint_schema()
        recover_interrupted()
        processor = AIArticleSearchProcessor()
        print(f"[{worker_name}] Started", flush=True)
        while True:
            submission_row = claim_next_submission()
            if submission_row is None:
                time.sleep(IDLE_SLEEP_SECONDS)
                continue
            try:
                print(f"[{worker_name}] Processing task {submission_row['id']}", flush=True)
                process_submission(processor, submission_row)
            except Exception as exc:
                print(f"[{worker_name}] Task {submission_row['id']} failed: {exc}", flush=True)
    finally:
        lock_conn.rollback()
        lock_conn.execute("SELECT pg_advisory_unlock(71940327)")
        lock_conn.commit()
        lock_conn.close()


def start_background_workers(worker_count=DEFAULT_WORKER_COUNT):
    global _worker_threads

    with _worker_lock:
        _worker_threads = [thread for thread in _worker_threads if thread.is_alive()]
        if len(_worker_threads) >= worker_count:
            return _worker_threads

        for worker_index in range(len(_worker_threads), worker_count):
            worker_name = f"AI-article-search-worker-{worker_index + 1}"
            thread = threading.Thread(
                target=run_forever,
                kwargs={"worker_name": worker_name},
                name=worker_name,
                daemon=True,
            )
            thread.start()
            _worker_threads.append(thread)

        return _worker_threads


if __name__ == "__main__":
    run_forever()


