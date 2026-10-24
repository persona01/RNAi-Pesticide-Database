"""Submission-scoped completed windows; no cross-session result reuse."""
import json
from backend_operator.ai_article_search_db import get_ai_article_search_db


def ensure_checkpoint_schema():
    conn = get_ai_article_search_db()
    try:
        conn.execute('''CREATE TABLE IF NOT EXISTS ai_reader_windows (
            submission_id BIGINT NOT NULL REFERENCES downstream_reference_submissions(id) ON DELETE CASCADE,
            window_index INTEGER NOT NULL, signature TEXT NOT NULL,
            payload JSONB NOT NULL, updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            PRIMARY KEY (submission_id, window_index, signature))''')
        conn.commit()
    finally:
        conn.close()


def load_window(submission_id, index, signature):
    conn = get_ai_article_search_db()
    try:
        row = conn.execute('''SELECT payload FROM ai_reader_windows
            WHERE submission_id=%s AND window_index=%s AND signature=%s''',
            (submission_id, index, signature)).fetchone()
        if row:
            payload = row['payload']
            payload = json.loads(payload) if isinstance(payload, str) else payload
            if payload.get('status') == 'done':
                return payload
        return None
    finally:
        conn.close()


def save_window(submission_id, index, signature, payload):
    conn = get_ai_article_search_db()
    try:
        conn.execute('''INSERT INTO ai_reader_windows (submission_id,window_index,signature,payload)
            VALUES (%s,%s,%s,%s) ON CONFLICT (submission_id,window_index,signature)
            DO UPDATE SET payload=EXCLUDED.payload,updated_at=NOW()''',
            (submission_id, index, signature, json.dumps(payload, ensure_ascii=False)))
        conn.commit()
    finally:
        conn.close()


def recover_interrupted():
    """Caller holds the exclusive Reader worker advisory lock."""
    conn = get_ai_article_search_db()
    try:
        conn.execute('''UPDATE downstream_reference_submissions SET
            status=CASE WHEN stage='cancelling' THEN 'cancelled' ELSE 'failed' END,
            stage=CASE WHEN stage='cancelling' THEN 'cancelled' ELSE 'interrupted' END,
            error_code=CASE WHEN stage='cancelling' THEN 'cancelled' ELSE 'worker_interrupted' END,
            error_message='Reading was interrupted. Completed sections were retained; resume manually.',
            warning_message=NULL,finished_at=NOW(),updated_at=NOW(),next_retry_at=NULL
            WHERE status IN ('processing','retrying')''')
        conn.commit()
    finally:
        conn.close()


def retry_submission(submission_id, session_id):
    conn = get_ai_article_search_db()
    try:
        row = conn.execute('''UPDATE downstream_reference_submissions SET
            status='queued',stage='queued',error_code=NULL,error_message=NULL,
            warning_message=NULL,finished_at=NULL,started_at=NULL,next_retry_at=NULL,updated_at=NOW()
            WHERE id=%s AND session_id=%s AND user_id IS NULL AND status IN ('failed','cancelled')
            RETURNING *''', (submission_id, session_id)).fetchone()
        conn.commit()
        return dict(row) if row else None
    finally:
        conn.close()
