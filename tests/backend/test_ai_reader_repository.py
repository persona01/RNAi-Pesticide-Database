from __future__ import annotations

import json
import os
import sys
import unittest
from unittest.mock import patch


BACKEND_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "backend"))
if BACKEND_ROOT not in sys.path:
    sys.path.insert(0, BACKEND_ROOT)

from backend_operator.ai_reader_repository import persist_ai_reader_entities
from backend_operator import ai_article_search_db


class RecordingConnection:
    def __init__(self):
        self.calls = []

    def execute(self, sql, params=None):
        self.calls.append((" ".join(sql.split()), params))

    def commit(self):
        self.calls.append(("COMMIT", None))

    def close(self):
        self.calls.append(("CLOSE", None))


def _reader_result():
    return {
        "schema_version": "ai-reader-entry-evidence",
        "entries": [{
            "entry_id": "entry-a",
            "target_genes": ["GeneA"],
            "rna_sequence": "ATGC",
            "sequence_status": "reported_exact",
            "categories": ["sigs"],
            "validation_status": "validated",
            "review_flags": [],
        }],
        "evidence_variants": [{
            "evidence_variant_id": "variant-a",
            "entry_id": "entry-a",
            "candidate_id": "w001-r001",
            "category": "sigs",
            "record": {"Target Gene": "GeneA", "Dosage": "1 ug"},
            "source_pages": [4],
            "validation_status": "validated",
            "review_flags": [],
        }],
        "quarantined_candidates": [{
            "candidate_id": "w001-r002",
            "category": "sigs",
            "record": {"Target Pest": "Example pest"},
            "source_pages": [5],
            "reason": "entry_identity_missing_target_gene",
            "gate_level": "hard",
        }],
        "db_projections": [{
            "projection_id": "projection-a",
            "entry_id": "entry-a",
            "evidence_variant_id": "variant-a",
            "category": "sigs",
            "record": {"Target Gene": "GeneA", "Dosage": "1 ug"},
            "validation_status": "validated",
            "review_flags": [],
        }],
    }


class AIReaderRepositoryTests(unittest.TestCase):
    def test_persists_entries_variants_and_projections_by_stable_ids(self):
        conn = RecordingConnection()

        persist_ai_reader_entities(
            conn,
            submission_id=17,
            result=_reader_result(),
            policy_version="ai-reader-policy",
        )

        entry_insert = next(
            call for call in conn.calls
            if "INSERT INTO downstream_reference_entries" in call[0]
        )
        variant_insert = next(
            call for call in conn.calls
            if "INSERT INTO downstream_reference_evidence_variants" in call[0]
        )
        projection_insert = next(
            call for call in conn.calls
            if "INSERT INTO downstream_reference_projections" in call[0]
        )
        quarantine_insert = next(
            call for call in conn.calls
            if "INSERT INTO downstream_reference_quarantined_candidates" in call[0]
        )
        self.assertEqual((17, "entry-a"), entry_insert[1][:2])
        self.assertEqual(["GeneA"], json.loads(entry_insert[1][2]))
        self.assertEqual((17, "variant-a", "entry-a"), variant_insert[1][:3])
        self.assertEqual(
            (17, "projection-a", "entry-a", "variant-a"),
            projection_insert[1][:4],
        )
        self.assertEqual((17, "w001-r002", "sigs"), quarantine_insert[1][:3])
        sql = " ".join(statement for statement, _ in conn.calls)
        self.assertNotIn("downstream_reference_observations", sql)
        self.assertNotIn("downstream_reference_treatment_arms", sql)
        self.assertNotIn("downstream_reference_curation_groups", sql)

    def test_rejects_projection_with_unknown_variant_before_writing(self):
        conn = RecordingConnection()
        result = _reader_result()
        result["db_projections"][0]["evidence_variant_id"] = "variant-missing"

        with self.assertRaisesRegex(ValueError, "unknown evidence_variant_id"):
            persist_ai_reader_entities(
                conn,
                submission_id=17,
                result=result,
                policy_version="ai-reader-policy",
            )

        self.assertEqual([], conn.calls)

    def test_rejects_unsupported_internal_schema_before_writing(self):
        conn = RecordingConnection()

        with self.assertRaisesRegex(ValueError, "entry-evidence"):
            persist_ai_reader_entities(
                conn,
                submission_id=17,
                result={"schema_version": "unsupported-schema"},
                policy_version="ai-reader-policy",
            )

        self.assertEqual([], conn.calls)

    def test_schema_bootstrap_creates_only_current_entity_tables(self):
        conn = RecordingConnection()
        ai_article_search_db._SCHEMA_READY = False

        with patch.object(ai_article_search_db, "get_db", return_value=conn):
            ai_article_search_db.ensure_ai_article_search_db()

        sql = " ".join(statement for statement, _ in conn.calls)
        self.assertIn("CREATE TABLE IF NOT EXISTS downstream_reference_entries", sql)
        self.assertIn(
            "CREATE TABLE IF NOT EXISTS downstream_reference_evidence_variants",
            sql,
        )
        self.assertIn("CREATE TABLE IF NOT EXISTS downstream_reference_projections", sql)
        self.assertIn(
            "CREATE TABLE IF NOT EXISTS downstream_reference_quarantined_candidates",
            sql,
        )
        self.assertIn("UNIQUE (submission_id, entry_id)", sql)
        self.assertIn("UNIQUE (submission_id, evidence_variant_id)", sql)
        self.assertIn("ADD COLUMN IF NOT EXISTS result_schema_version TEXT", sql)
        for old_table in (
            "downstream_reference_observations",
            "downstream_reference_treatment_arms",
            "downstream_reference_curation_groups",
            "downstream_reference_records",
        ):
            self.assertNotIn(old_table, sql)


if __name__ == "__main__":
    unittest.main()
