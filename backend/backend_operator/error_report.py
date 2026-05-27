import json
import os
import traceback
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from config import AI_READER_ERROR_REPORT_DIR


def write_error_report(
    pipeline_name: str,
    exc: BaseException,
    *,
    task_id: Optional[int] = None,
    session_id: Optional[str] = None,
    source_file: Optional[str] = None,
    file_path: Optional[str] = None,
    extra: Optional[Dict[str, Any]] = None,
) -> str:
    """Persist a structured error report for either AI_reader pipeline."""
    os.makedirs(AI_READER_ERROR_REPORT_DIR, exist_ok=True)

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    safe_pipeline = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in (pipeline_name or "unknown"))
    report_name = f"{timestamp}_{safe_pipeline}_{os.getpid()}_{os.urandom(4).hex()}.json"
    report_path = os.path.join(AI_READER_ERROR_REPORT_DIR, report_name)

    payload: Dict[str, Any] = {
        "pipeline_name": pipeline_name,
        "task_id": task_id,
        "session_id": session_id,
        "source_file": source_file,
        "file_path": file_path,
        "error_type": exc.__class__.__name__,
        "error_message": str(exc),
        "traceback": traceback.format_exc(),
        "created_at": timestamp,
    }
    if extra:
        payload["extra"] = extra

    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    return report_path
