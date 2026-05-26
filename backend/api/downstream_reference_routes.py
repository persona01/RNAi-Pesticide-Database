import hashlib
import json
import os
import uuid
from io import BytesIO

from flask import Blueprint, jsonify, request
from werkzeug.utils import secure_filename
from pypdf import PdfReader

from backend_operator.downstream_reference_db import (
    cancel_submission,
    count_active_submissions,
    count_recent_submissions,
    create_submission,
    get_submission_for_requester,
)
from backend_operator.error_report import write_error_report
from auth.service import get_current_user
from config import (
    DOWNSTREAM_REFERENCE_ALLOW_ANONYMOUS,
    DOWNSTREAM_REFERENCE_MAX_CONCURRENT_TASKS,
    DOWNSTREAM_REFERENCE_MAX_PAGES,
    DOWNSTREAM_REFERENCE_MAX_REQUESTS_PER_DAY,
    DOWNSTREAM_REFERENCE_MAX_UPLOAD_MB,
    DOWNSTREAM_REFERENCE_REQUIRE_AUTH,
    DOWNSTREAM_REFERENCE_UPLOAD_DIR,
)

downstream_reference_bp = Blueprint('downstream_reference', __name__)
SESSION_HEADER = 'X-Downstream-Reference-Session'
MAX_UPLOAD_BYTES = DOWNSTREAM_REFERENCE_MAX_UPLOAD_MB * 1024 * 1024


def _get_session_id():
    session_id = request.headers.get(SESSION_HEADER) or request.form.get('session_id')
    if not session_id and request.is_json:
        session_id = (request.json or {}).get('session_id')
    if session_id:
        return str(session_id).strip()
    return ""


def _require_session_id():
    session_id = _get_session_id()
    if not session_id:
        return None, (jsonify({"error": "Missing downstream reference session id"}), 400)
    return session_id, None


def _get_request_user():
    return get_current_user()


def _enforce_access(session_id: str):
    user = _get_request_user()
    if DOWNSTREAM_REFERENCE_REQUIRE_AUTH and user is None:
        return None, (jsonify({"error": "Authentication required"}), 401)
    if user is None and not DOWNSTREAM_REFERENCE_ALLOW_ANONYMOUS:
        return None, (jsonify({"error": "Anonymous uploads are disabled"}), 403)
    return user, None


def _row_to_task_payload(row):
    result_data = None
    if row["result_json"]:
        if isinstance(row["result_json"], (dict, list)):
            result_data = row["result_json"]
        else:
            try:
                result_data = json.loads(row["result_json"])
            except Exception:
                result_data = None

    payload = {
        "task_id": row["id"],
        "session_id": row["session_id"],
        "source_file": row["source_file"],
        "file_path": row["file_path"],
        "mime_type": row["mime_type"],
        "sha256": row["sha256"],
        "category": row["category"],
        "status": row["status"],
        "stage": row["stage"],
        "progress": row["progress"],
        "attempt_count": row["attempt_count"],
        "next_retry_at": row["next_retry_at"],
        "is_irrelevant": bool(row["is_irrelevant"]),
        "classification_reasoning": row["classification_reasoning"],
        "error_code": row["error_code"],
        "error_message": row["error_message"],
        "warning_message": row["warning_message"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "started_at": row["started_at"],
        "finished_at": row["finished_at"],
        "reviewed_at": row["reviewed_at"],
        "review_note": row["review_note"],
    }

    if result_data is not None:
        payload["data"] = result_data

    return payload

@downstream_reference_bp.route('/extract', methods=['POST'])
def queue_pdf_extraction():
    session_id, error_response = _require_session_id()
    if error_response:
        return error_response
    user, access_error = _enforce_access(session_id)
    if access_error:
        return access_error

    if 'file' not in request.files:
        return jsonify({"error": "No file part in the request"}), 400

    file = request.files['file']
    if file.filename == '':
        return jsonify({"error": "No selected file"}), 400

    if not file.filename.lower().endswith('.pdf'):
        return jsonify({"error": "Invalid file format, only PDF is allowed"}), 400

    if request.content_length and request.content_length > MAX_UPLOAD_BYTES:
        return jsonify({"error": f"File too large. Maximum allowed size is {DOWNSTREAM_REFERENCE_MAX_UPLOAD_MB} MB."}), 413

    requester_user_id = int(user["id"]) if user else None
    recent_submission_count = count_recent_submissions(
        session_id=session_id,
        user_id=requester_user_id,
    )
    if recent_submission_count >= DOWNSTREAM_REFERENCE_MAX_REQUESTS_PER_DAY:
        return jsonify({
            "error": "Daily document extraction quota exceeded",
            "daily_limit": DOWNSTREAM_REFERENCE_MAX_REQUESTS_PER_DAY,
        }), 429

    active_submission_count = count_active_submissions(
        session_id=session_id,
        user_id=requester_user_id,
    )
    if active_submission_count >= DOWNSTREAM_REFERENCE_MAX_CONCURRENT_TASKS:
        return jsonify({
            "error": "Too many active extraction tasks",
            "concurrent_limit": DOWNSTREAM_REFERENCE_MAX_CONCURRENT_TASKS,
        }), 429

    filename = secure_filename(file.filename)
    unique_filename = f"{uuid.uuid4().hex}_{filename}"
    saved_path = os.path.join(DOWNSTREAM_REFERENCE_UPLOAD_DIR, unique_filename)

    try:
        file_head = file.stream.read(5)
        file.stream.seek(0)
        if file_head != b'%PDF-':
            return jsonify({"error": "Invalid PDF file signature"}), 400

        pdf_bytes = file.read()
        file.seek(0)
        if len(pdf_bytes) > MAX_UPLOAD_BYTES:
            return jsonify({"error": f"File too large. Maximum allowed size is {DOWNSTREAM_REFERENCE_MAX_UPLOAD_MB} MB."}), 413

        pdf_reader = PdfReader(BytesIO(pdf_bytes))
        if len(pdf_reader.pages) > DOWNSTREAM_REFERENCE_MAX_PAGES:
            return jsonify({
                "error": f"PDF exceeds the maximum supported page count ({DOWNSTREAM_REFERENCE_MAX_PAGES}).",
            }), 413

        file.save(saved_path)

        sha256_hash = hashlib.sha256()
        sha256_hash.update(pdf_bytes)
        file_sha256 = sha256_hash.hexdigest()

        submission_id = create_submission(
            user_id=requester_user_id,
            session_id=session_id,
            source_file=filename,
            category='',
            file_path=saved_path,
            mime_type='application/pdf',
            sha256=file_sha256,
        )

        return jsonify({
            "message": "Task queued",
            "task_id": submission_id,
            "status": "queued",
        }), 202
    except Exception as e:
        import traceback
        traceback.print_exc()
        if os.path.exists(saved_path):
            os.remove(saved_path)
        try:
            write_error_report(
                "downstream_reference_upload",
                e,
                session_id=session_id,
                source_file=file.filename,
                file_path=saved_path,
                extra={"stage": "queue_pdf_extraction"},
            )
        except Exception:
            pass
        return jsonify({
            "error": "Failed to queue extraction task",
            "details": str(e),
        }), 500


@downstream_reference_bp.route('/tasks/<int:task_id>', methods=['GET'])
def get_task_status(task_id):
    session_id, error_response = _require_session_id()
    if error_response:
        return error_response
    user, access_error = _enforce_access(session_id)
    if access_error:
        return access_error

    row = get_submission_for_requester(task_id, session_id, int(user["id"]) if user else None)
    if row is None:
        return jsonify({"error": "Task not found"}), 404

    return jsonify(_row_to_task_payload(row))


@downstream_reference_bp.route('/tasks/<int:task_id>/cancel', methods=['POST'])
def cancel_task(task_id):
    session_id, error_response = _require_session_id()
    if error_response:
        return error_response
    user, access_error = _enforce_access(session_id)
    if access_error:
        return access_error

    row = cancel_submission(task_id, session_id, int(user["id"]) if user else None)
    if row is None:
        return jsonify({"error": "Task not found"}), 404
    return jsonify(_row_to_task_payload(row))
