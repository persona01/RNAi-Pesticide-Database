from __future__ import annotations

import sys
import unittest
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from api.ai_article_search_routes import _row_to_task_payload


class AIArticleSearchRoutesTests(unittest.TestCase):
    def test_task_payload_does_not_expose_server_file_path(self):
        row = {
            "id": 7,
            "session_id": "session",
            "source_file": "paper.pdf",
            "file_path": "D:/private/uploads/paper.pdf",
            "mime_type": "application/pdf",
            "sha256": "abc",
            "category": "sigs",
            "status": "done",
            "stage": "completed",
            "progress": 100,
            "attempt_count": 1,
            "next_retry_at": None,
            "is_irrelevant": False,
            "classification_reasoning": "ok",
            "result_json": {"schema_version": "ai-reader-result", "display_records": []},
            "error_code": None,
            "error_message": None,
            "warning_message": None,
            "created_at": None,
            "updated_at": None,
            "started_at": None,
            "finished_at": None,
            "reviewed_at": None,
            "review_note": None,
        }

        payload = _row_to_task_payload(row)

        self.assertNotIn("file_path", payload)
        self.assertEqual("ai-reader-result", payload["data"]["schema_version"])

    def test_legacy_result_is_rejected_instead_of_silently_adapted(self):
        row = {
            "id": 8, "session_id": "session", "source_file": "old.pdf",
            "file_path": "D:/private/old.pdf", "mime_type": "application/pdf", "sha256": "def",
            "category": "sigs", "status": "done", "stage": "completed", "progress": 100,
            "attempt_count": 1, "next_retry_at": None, "is_irrelevant": False,
            "classification_reasoning": "legacy", "error_code": None, "error_message": None,
            "warning_message": None, "created_at": None, "updated_at": None, "started_at": None,
            "finished_at": None, "reviewed_at": None, "review_note": None,
            "result_json": {
                "category": "sigs", "classification_reasoning": "legacy",
                "normalized_records": [{"Target Gene": "GeneA", "__evidence": {"secret": True}}],
            },
        }

        with self.assertRaisesRegex(ValueError, "Unsupported stored AI Reader schema"):
            _row_to_task_payload(row)


if __name__ == "__main__":
    unittest.main()
