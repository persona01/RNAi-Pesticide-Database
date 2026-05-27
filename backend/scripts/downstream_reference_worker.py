import json
import os
import threading
import time

sys_path_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
import sys

sys.path.append(sys_path_root)

from backend_operator.downstream_reference_db import get_downstream_reference_db
from backend_operator.downstream_reference_db import (
    claim_next_submission,
    get_submission,
    log_submission,
    set_submission_warning,
    update_submission_progress,
)
from backend_operator.error_report import write_error_report
from scripts.db_sync import map_extracted_to_db
from services.downstream_reference_extractor import DownstreamReferenceProcessor, TaskCancelledError

MAX_ATTEMPTS = 3
RETRY_DELAY_SECONDS = 20
IDLE_SLEEP_SECONDS = 3
DEFAULT_WORKER_COUNT = 1
CONGESTION_MESSAGE = "Downstream reference extraction is congested. Please try again later."
_worker_threads = []
_worker_lock = threading.Lock()

def _persist_result(conn, submission_id, result, source_file, file_path, mime_type, sha256):
    category = (result.get("category") or "").lower()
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
            updated_at = NOW()
        WHERE id = %s
        """,
        (
            category,
            bool(result.get("is_irrelevant")),
            result.get("classification_reasoning"),
            json.dumps(result, ensure_ascii=False),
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

    conn.execute("DELETE FROM downstream_reference_records WHERE submission_id = %s", (submission_id,))
    records = result.get("records", [])
    normalized_records = result.get("normalized_records", [])
    for index, record in enumerate(records):
        db_record = normalized_records[index] if index < len(normalized_records) else map_extracted_to_db(category, record, "")
        conn.execute(
            """
            INSERT INTO downstream_reference_records (submission_id, record_index, raw_extracted_json, mapped_db_json)
            VALUES (%s, %s, %s, %s)
            """,
            (
                submission_id,
                index,
                json.dumps(record, ensure_ascii=False),
                json.dumps(db_record, ensure_ascii=False),
            ),
        )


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
    attempt_count = int(submission_row["attempt_count"] or 0)
    error_message = str(exc)
    retryable = attempt_count < MAX_ATTEMPTS

    if retryable:
        conn.execute(
            """
            UPDATE downstream_reference_submissions
            SET status = 'retrying',
                stage = 'retry_wait',
                progress = 0,
                next_retry_at = NOW() + (%s * INTERVAL '1 second'),
                error_code = 'retryable_error',
                error_message = %s,
                updated_at = NOW()
            WHERE id = %s
            """,
            (RETRY_DELAY_SECONDS, error_message, submission_id),
        )
        log_submission(conn, submission_id, 'retry', 'worker', f'Retry scheduled after error: {error_message}')
    else:
        conn.execute(
            """
            UPDATE downstream_reference_submissions
            SET status = 'failed',
                stage = 'failed',
                progress = 100,
                finished_at = NOW(),
                error_code = 'terminal_error',
                error_message = %s,
                updated_at = NOW()
            WHERE id = %s
            """,
            (error_message, submission_id),
        )
        log_submission(conn, submission_id, 'fail', 'worker', f'Final failure: {error_message}')


def process_submission(processor, submission_row):
    conn = get_downstream_reference_db()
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

        def report_congestion(_label):
            _set_warning_message(submission_id, CONGESTION_MESSAGE)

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

        log_submission(conn, submission_id, 'start', 'worker', 'Downstream reference extraction started.')
        conn.commit()

        if _is_cancel_requested(submission_id):
            raise TaskCancelledError("Task cancelled by user.")

        result = processor.process_pdf(
            file_path,
            progress_callback=report_progress,
            cancel_callback=lambda: _is_cancel_requested(submission_id),
            stage_callback=report_stage,
            slow_request_callback=report_congestion,
            clear_warning_callback=clear_congestion,
        )
        result["task_id"] = submission_id
        result["source_file"] = source_file
        result["file_path"] = file_path
        result["mime_type"] = mime_type
        result["sha256"] = sha256

        _persist_result(conn, submission_id, result, source_file, file_path, mime_type, sha256)
        _clear_warning_message(submission_id, conn)
        log_submission(conn, submission_id, 'done', 'worker', 'Downstream reference extraction completed successfully.')
        conn.commit()
    except TaskCancelledError as exc:
        conn.rollback()
        cancel_conn = get_downstream_reference_db()
        try:
            _clear_warning_message(submission_row["id"], cancel_conn)
            _mark_cancelled(cancel_conn, submission_row["id"], str(exc))
            cancel_conn.commit()
        finally:
            cancel_conn.close()
    except Exception as exc:
        conn.rollback()
        failure_conn = get_downstream_reference_db()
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
                "downstream_reference",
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


def run_forever(worker_name="downstream-reference-worker"):
    processor = DownstreamReferenceProcessor()
    print(f"[{worker_name}] Started")

    while True:
        submission_row = claim_next_submission()
        if submission_row is None:
            time.sleep(IDLE_SLEEP_SECONDS)
            continue

        try:
            print(f"[{worker_name}] Processing task {submission_row['id']}")
            process_submission(processor, submission_row)
        except Exception as exc:
            print(f"[{worker_name}] Task {submission_row['id']} failed: {exc}")
            time.sleep(1)


def start_background_workers(worker_count=DEFAULT_WORKER_COUNT):
    global _worker_threads

    with _worker_lock:
        _worker_threads = [thread for thread in _worker_threads if thread.is_alive()]
        if len(_worker_threads) >= worker_count:
            return _worker_threads

        for worker_index in range(len(_worker_threads), worker_count):
            worker_name = f"downstream-reference-worker-{worker_index + 1}"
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
