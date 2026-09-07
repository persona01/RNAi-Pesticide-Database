from __future__ import annotations

import sys
import unittest
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from services.ai_reader_pipeline.presentation import build_public_result


class AIReaderPresenterTests(unittest.TestCase):
    def test_public_result_exposes_only_projection_whitelist(self):
        internal_run = {
            "schema_version": "ai-reader-entry-evidence",
            "pipeline_version": "ai-reader-pipeline",
            "policy_version": "ai-reader-policy",
            "prompt_version": "ai-reader-prompt",
            "entries": [{
                "entry_id": "entry-1",
                "target_genes": ["GeneA"],
                "secret": "internal",
            }],
            "evidence_variants": [{
                "evidence_variant_id": "variant-1",
                "entry_id": "entry-1",
                "source_pages": [3],
                "secret": "raw",
            }],
            "db_projections": [{
                "projection_id": "projection-1",
                "entry_id": "entry-1",
                "evidence_variant_id": "variant-1",
                "category": "sigs",
                "validation_status": "needs_review",
                "review_flags": ["owner_quote_missing"],
                "record": {
                    "Target Pest": "Example pest",
                    "Target Gene": "GeneA",
                    "RNA Type": "dsRNA",
                    "__source_pages": [3],
                },
            }],
        }

        public = build_public_result(
            internal_run,
            classification={"is_relevant": True, "categories": ["sigs"], "reasoning": "ok"},
            document={"sha256": "abc", "source_file": "paper.pdf", "file_path": "D:/private/paper.pdf"},
        )

        self.assertEqual("ai-reader-result", public["schema_version"])
        self.assertEqual(["projection-1"], [row["projection_id"] for row in public["display_records"]])
        self.assertEqual("entry-1", public["display_records"][0]["entry_id"])
        self.assertEqual("variant-1", public["display_records"][0]["evidence_variant_id"])
        self.assertNotIn("__source_pages", public["display_records"][0]["record"])
        serialized = repr(public)
        self.assertNotIn("entries", public)
        self.assertNotIn("evidence_variants", serialized)
        self.assertNotIn("file_path", serialized)
        self.assertEqual(1, public["summary"]["entry_count"])
        self.assertEqual(1, public["summary"]["evidence_variant_count"])
        self.assertTrue(public["summary"]["review_required"])

    def test_public_fields_are_scoped_to_projection_category(self):
        internal_run = {
            "schema_version": "ai-reader-entry-evidence",
            "pipeline_version": "ai-reader-pipeline",
            "policy_version": "ai-reader-policy",
            "prompt_version": "test-prompt",
            "entries": [{"entry_id": "entry-h", "target_genes": ["GeneH"]}],
            "evidence_variants": [{
                "evidence_variant_id": "variant-h",
                "entry_id": "entry-h",
            }],
            "db_projections": [{
                "projection_id": "higs-projection",
                "entry_id": "entry-h",
                "evidence_variant_id": "variant-h",
                "category": "higs",
                "validation_status": "validated",
                "record": {
                    "Target Pest": "Example pest",
                    "Target Gene": "GeneH",
                    "RNA Type": "hpRNA",
                    "Transgenic Plant": "Transgenic tomato",
                    "Delivery Material": "Naked RNA",
                    "Dosage": "5 ug",
                    "Application Method": "leaf feeding",
                },
            }],
        }

        public = build_public_result(
            internal_run,
            classification={"is_relevant": True, "categories": ["higs"], "reasoning": "ok"},
            document={"sha256": "abc", "source_file": "paper.pdf"},
        )

        record = public["display_records"][0]["record"]
        self.assertIn("Transgenic Plant", record)
        for field in ("Delivery Material", "Dosage", "Application Method"):
            self.assertNotIn(field, record)

    def test_quarantined_records_trigger_review_without_public_candidate_leak(self):
        internal_run = {
            "schema_version": "ai-reader-entry-evidence",
            "pipeline_version": "ai-reader-pipeline",
            "policy_version": "ai-reader-policy",
            "prompt_version": "test-prompt",
            "entries": [],
            "evidence_variants": [],
            "db_projections": [],
            "diagnostics": {
                "extraction": {
                    "records": {
                        "quarantined_count": 1,
                        "quarantined": [{
                            "record_index": 0,
                            "category": "sigs",
                            "field": "Target Gene",
                            "reason": "required_absent",
                            "record": {"Category": "sigs", "Target Pest": "Example pest"},
                        }],
                    },
                },
            },
        }

        public = build_public_result(
            internal_run,
            classification={
                "is_relevant": True,
                "categories": ["sigs"],
                "reasoning": "candidate quarantined",
            },
            document={"sha256": "abc", "source_file": "paper.pdf"},
        )

        self.assertFalse(public["classification"]["is_irrelevant"])
        self.assertEqual([], public["display_records"])
        self.assertEqual(1, public["summary"]["quarantined_record_count"])
        self.assertTrue(public["summary"]["review_required"])
        self.assertNotIn("required_absent", repr(public))


if __name__ == "__main__":
    unittest.main()
