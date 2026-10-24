from __future__ import annotations

import json
import sys
import unittest
from unittest.mock import patch
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from workers.ai_article_search_worker import _diagnostic_summary, _persist_result
from services.ai_article_search_processor import AIReaderProcessOutput


class _Connection:
    def __init__(self):
        self.calls = []

    def execute(self, sql, params=None):
        self.calls.append((" ".join(sql.split()), params))


class AIArticleSearchWorkerTests(unittest.TestCase):
    def test_frozen_eligibility_count_is_preserved_in_diagnostic_summary(self):
        summary = _diagnostic_summary({
            "diagnostics": {
                "extraction": {
                    "eligibility": {
                        "mode": "frozen",
                        "input_count": 3,
                        "accepted_count": 0,
                        "rejected_count": 0,
                        "uncertain_count": 0,
                        "published_without_judge_count": 3,
                    }
                }
            }
        })

        self.assertEqual("frozen", summary["eligibility"]["mode"])
        self.assertEqual(
            3,
            summary["eligibility"]["published_without_judge_count"],
        )

    def test_persists_public_and_internal_entry_variant_entities(self):
        output = AIReaderProcessOutput(
            public_result={
                "schema_version": "ai-reader-result",
                "pipeline_version": "ai-reader-pipeline",
                "policy_version": "ai-reader-policy",
                "prompt_version": "ai-reader-prompt",
                "document": {"source_file": "", "sha256": ""},
                "classification": {
                    "is_irrelevant": False,
                    "primary_category": "sigs",
                    "reasoning": "target treatment",
                },
                "display_records": [{
                    "projection_id": "projection-1",
                    "entry_id": "entry-1",
                    "evidence_variant_id": "variant-1",
                    "record": {"Target Gene": "GeneA"},
                }],
            },
            internal_result={
                "schema_version": "ai-reader-entry-evidence",
                "entries": [{
                    "entry_id": "entry-1",
                    "target_genes": ["GeneA"],
                    "rna_sequence": "",
                    "sequence_status": "not_reported",
                    "categories": ["sigs"],
                    "validation_status": "validated",
                    "review_flags": [],
                }],
                "evidence_variants": [{
                    "evidence_variant_id": "variant-1",
                    "entry_id": "entry-1",
                    "candidate_id": "w001-r001",
                    "category": "sigs",
                    "record": {"Target Gene": "GeneA"},
                    "source_pages": [1],
                    "validation_status": "validated",
                    "review_flags": [],
                }],
                "db_projections": [{
                    "projection_id": "projection-1",
                    "entry_id": "entry-1",
                    "evidence_variant_id": "variant-1",
                    "category": "sigs",
                    "record": {"Target Gene": "GeneA"},
                    "validation_status": "validated",
                    "review_flags": [],
                }],
                "diagnostics": {
                    "extraction": {
                        "eligibility": {
                            "mode": "judge",
                            "input_count": 2,
                            "accepted_count": 1,
                            "rejected_count": 1,
                            "uncertain_count": 0,
                            "rejected": [{
                                "record": {"Target Gene": "must-not-persist"},
                                "eligibility": {"reason_code": "explicit_water_control"},
                            }],
                        },
                        "fields": {
                            "rejected_count": 1,
                            "rejections": [{
                                "field": "Gene Type",
                                "raw_value": "must-not-persist",
                                "reason": "field_suspended",
                            }],
                        },
                    }
                },
            },
        )
        conn = _Connection()

        _persist_result(
            conn, 17, output, "paper.pdf", "D:/private/paper.pdf", "application/pdf", "a" * 64
        )

        sql = " ".join(statement for statement, _ in conn.calls)
        self.assertIn("INSERT INTO downstream_reference_entries", sql)
        self.assertIn("INSERT INTO downstream_reference_evidence_variants", sql)
        self.assertIn("INSERT INTO downstream_reference_projections", sql)
        self.assertNotIn("downstream_reference_records", sql)
        self.assertNotIn("downstream_reference_observations", sql)
        submission_update = next(call for call in conn.calls if "SET category =" in call[0])
        public = next(
            json.loads(value)
            for value in submission_update[1]
            if isinstance(value, str) and value.startswith("{") and "schema_version" in value
        )
        self.assertEqual("a" * 64, public["document"]["sha256"])
        self.assertNotIn("file_path", repr(public))
        diagnostics_insert = next(
            call
            for call in conn.calls
            if "INSERT INTO downstream_reference_logs" in call[0]
            and call[1][1] == "diagnostics"
        )
        diagnostic_summary = json.loads(diagnostics_insert[1][3])
        self.assertEqual(1, diagnostic_summary["eligibility"]["rejected_count"])
        self.assertEqual(
            {"explicit_water_control": 1},
            diagnostic_summary["eligibility"]["reason_counts"],
        )
        self.assertEqual(
            {"field_suspended": 1},
            diagnostic_summary["fields"]["reason_counts"],
        )
        self.assertNotIn("must-not-persist", diagnostics_insert[1][3])
        self.assertNotIn("must-not-persist", json.dumps(public))
        self.assertIn("INSERT INTO fact_graph_publications", sql)

    def test_compile_failure_writes_nothing(self):
        conn = _Connection()
        output = AIReaderProcessOutput(public_result={}, internal_result={"schema_version": "wrong"})
        with self.assertRaises(ValueError):
            _persist_result(conn, 17, output, "paper.pdf", "paper.pdf", "application/pdf", "a" * 64)
        self.assertEqual([], conn.calls)

    def test_publication_failure_rolls_back_worker_result_transaction(self):
        from workers import ai_article_search_worker as worker
        from unittest.mock import MagicMock
        conn, failure_conn = MagicMock(), MagicMock()
        failure_conn.execute.return_value.fetchone.return_value = None
        row = dict(id=17, source_file="paper.pdf", file_path="paper.pdf", mime_type="application/pdf", sha256="a" * 64)
        processor = MagicMock()
        with patch.object(worker, "get_ai_article_search_db", side_effect=[conn, failure_conn]), \
             patch.object(worker, "_is_cancel_requested", return_value=False), \
             patch.object(worker, "_persist_result", side_effect=RuntimeError("graph publication failed")), \
             patch.object(worker, "write_error_report"):
            with self.assertRaisesRegex(RuntimeError, "graph publication failed"):
                worker.process_submission(processor, row)
        conn.rollback.assert_called_once()
        # Only the pre-extraction status/log updates were committed.
        self.assertEqual(2, conn.commit.call_count)


if __name__ == "__main__":
    unittest.main()
