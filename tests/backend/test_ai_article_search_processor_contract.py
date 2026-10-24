from __future__ import annotations

import sys
import tempfile
import unittest
import json
from pathlib import Path
from types import SimpleNamespace


BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from services.ai_article_search_processor import AIArticleSearchProcessor


class _Parser:
    def parse_pdf(self, file_path, progress_callback=None, max_pages=None, cancel_callback=None):
        if cancel_callback:
            cancel_callback()
        return [{
            "page_num": 1,
            "content": "Example pest received GeneA dsRNA in artificial diet. eGFP was the comparator.",
            "text_content": "",
            "ocr_content": "",
            "image_count": 0,
            "large_image_count": 0,
        }]


class AIArticleSearchProcessorContractTests(unittest.TestCase):
    @staticmethod
    def _processor():
        processor = AIArticleSearchProcessor.__new__(AIArticleSearchProcessor)
        processor.parser = _Parser()
        processor.llm = SimpleNamespace(model='test-model', thinking_mode='disabled')
        processor.classify = lambda *_args, **_kwargs: {
            "is_relevant": True,
            "category": "sigs",
            "categories": ["sigs"],
            "reasoning": "relevant",
        }
        processor.extract_records = lambda *_args, **_kwargs: [
            {
                "category": "sigs",
                "target_pest": "Example pest", "target_gene": "GeneA", "rna_type": "dsRNA",
                "rna_sequence": "AUGC",
                "feeding_material": "artificial diet", "phenotypic_result": "50% mortality",
                "owner_binding": {
                    "target_genes": ["GeneA"],
                    "measured_genes": [],
                    "source_quote": "GeneA dsRNA",
                },
            },
            {
                "category": "sigs",
                "target_pest": "Example pest", "target_gene": "GeneA", "rna_type": "dsRNA",
                "rna_sequence": "AUGC",
                "delivery_material": "chitosan nanoparticles",
                "feeding_material": "artificial diet", "phenotypic_result": "70% mortality",
                "owner_binding": {
                    "target_genes": ["GeneA"],
                    "measured_genes": [],
                    "source_quote": "GeneA dsRNA",
                },
            },
        ]

        def judge_all_eligible(messages, **_kwargs):
            payload = json.loads(messages[1]["content"])
            quote = payload["source_window"]
            return {
                "decisions": [
                    {
                        "candidate_id": item["candidate_id"],
                        "decision": "eligible",
                        "role": "intended_target",
                        "reason_code": "test_fixture_target",
                        "source_quote": quote,
                    }
                    for item in payload["candidates"]
                ]
            }

        processor._run_llm_json = judge_all_eligible
        def extract_window(categories, text, **kwargs):
            records = processor.extract_records(categories, text, **kwargs)
            return {'status': 'done', 'records': records, 'cpr': {}, 'report_data': None,
                    'diagnostic': {'candidate_count': len(records), 'source_pages': []}}
        processor.extract_window = extract_window
        return processor

    def test_production_result_is_entry_and_evidence_variant_contract(self):
        processor = self._processor()

        result = processor.process_pdf("paper.pdf")

        self.assertEqual("ai-reader-result", result["schema_version"])
        self.assertEqual(2, len(result["display_records"]))
        self.assertEqual(1, result["summary"]["entry_count"])
        self.assertEqual(2, result["summary"]["evidence_variant_count"])
        self.assertEqual("GeneA", result["display_records"][0]["record"]["Target Gene"])
        self.assertNotIn("Delivery Material", result["display_records"][0]["record"])
        self.assertEqual(
            "chitosan nanoparticles",
            result["display_records"][1]["record"]["Delivery Material"],
        )
        self.assertNotIn("records", result)
        self.assertNotIn("normalized_records", result)
        self.assertNotIn("curation_shadow", result)

    def test_stable_ids_follow_pdf_content_not_file_location(self):
        processor = self._processor()
        with tempfile.TemporaryDirectory() as first_dir, tempfile.TemporaryDirectory() as second_dir:
            first = Path(first_dir) / "first.pdf"
            second = Path(second_dir) / "renamed.pdf"
            first.write_bytes(b"same-pdf-content")
            second.write_bytes(b"same-pdf-content")

            first_result = processor.run_pdf(str(first)).internal_result
            second_result = processor.run_pdf(str(second)).internal_result

        self.assertEqual(first_result["document_id"], second_result["document_id"])
        self.assertEqual(
            first_result["db_projections"][0]["projection_id"],
            second_result["db_projections"][0]["projection_id"],
        )

    def test_empty_full_coverage_run_does_not_repeat_the_same_text(self):
        processor = self._processor()
        expected = processor.extract_records(None, None)
        calls = []

        def extract(_categories, text, **_kwargs):
            calls.append(text)
            return [] if len(calls) == 1 else expected

        processor.extract_records = extract

        result = processor.run_pdf("paper.pdf")

        self.assertEqual(1, len(calls))
        self.assertEqual(0, len(result.internal_result["db_projections"]))
        diagnostics = result.internal_result["diagnostics"]["extraction"]
        self.assertFalse(diagnostics["recovery_attempted"])
        self.assertEqual(0, diagnostics["window_candidate_count"])
        self.assertEqual(0, diagnostics["total_candidate_count"])
        self.assertEqual(0, diagnostics["stage_counts"]["entries"])
        self.assertEqual(0, diagnostics["stage_counts"]["evidence_variants"])
        self.assertEqual(0, diagnostics["stage_counts"]["projections"])

    def test_internal_result_records_per_window_extraction_diagnostics(self):
        processor = self._processor()

        result = processor.run_pdf("paper.pdf")

        diagnostics = result.internal_result["diagnostics"]["extraction"]
        self.assertFalse(diagnostics["recovery_attempted"])
        self.assertEqual(2, diagnostics["total_candidate_count"])
        self.assertEqual([], diagnostics["windows"][0]["source_pages"])
        self.assertEqual(2, diagnostics["windows"][0]["candidate_count"])
        self.assertEqual(1, diagnostics["stage_counts"]["entries"])
        self.assertEqual(2, diagnostics["stage_counts"]["evidence_variants"])
        self.assertEqual(2, diagnostics["stage_counts"]["projections"])


if __name__ == "__main__":
    unittest.main()
