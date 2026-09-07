from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from services.ai_article_search_processor import AIArticleSearchProcessor, ExtractionSchemaError


def _page(page_num: int, content: str) -> dict:
    return {
        "page_num": page_num,
        "content": content,
        "text_content": content,
        "ocr_content": "",
        "image_count": 0,
        "large_image_count": 0,
    }


class _Parser:
    def __init__(self, pages):
        self.pages = pages

    def parse_pdf(self, file_path, progress_callback=None, max_pages=None):
        return list(self.pages)


class AIArticleSearchProcessorTests(unittest.TestCase):
    def _processor(self, pages, classification, records):
        processor = AIArticleSearchProcessor.__new__(AIArticleSearchProcessor)
        processor.parser = _Parser(pages)
        processor.llm = None
        processor.classification_inputs = []
        processor.extraction_inputs = []

        def classify(text, **_kwargs):
            processor.classification_inputs.append(text)
            payload = dict(classification)
            payload.setdefault("categories", [payload.get("category", "sigs")])
            return payload

        def extract(categories, text, **_kwargs):
            processor.extraction_inputs.append((categories, text))
            return [dict(record) for record in records]

        processor.classify = classify
        processor.extract_records = extract

        def judge_all_eligible(messages, **_kwargs):
            payload = json.loads(messages[1]["content"])
            return {
                "decisions": [
                    {
                        "candidate_id": item["candidate_id"],
                        "decision": "eligible",
                        "role": "intended_target",
                        "reason_code": "test_fixture_target",
                        "source_quote": payload["source_window"],
                    }
                    for item in payload["candidates"]
                ]
            }

        processor._run_llm_json = judge_all_eligible
        return processor

    def test_all_body_pages_reach_extraction_without_classifier(self):
        pages = [_page(index, "background") for index in range(1, 7)]
        pages.append(_page(7, "results dsRNA target gene mortality"))
        processor = self._processor(
            pages,
            {"is_relevant": True, "category": "sigs", "reasoning": "ok"},
            [{"target_pest": "Pest A", "target_gene": "CHS1", "rna_type": "dsRNA"}],
        )

        processor.process_pdf("paper.pdf")

        self.assertEqual([], processor.classification_inputs)
        self.assertIn("--- Page 7 ---", processor.extraction_inputs[0][1])

    def test_extraction_uses_full_coverage_windows_not_evidence_page_selection(self):
        pages = [
            _page(1, "title"), _page(2, "background"),
            _page(3, "results dsRNA target gene mortality"),
            _page(4, "background"), _page(5, "background"), _page(6, "background"),
            _page(7, "background"), _page(8, "Table LC50 dosage dsRNA target gene"),
        ]
        processor = self._processor(
            pages,
            {"is_relevant": True, "category": "sigs", "reasoning": "ok"},
            [{"target_pest": "Pest A", "target_gene": "CHS1", "rna_type": "dsRNA"}],
        )

        processor.process_pdf("paper.pdf")

        self.assertEqual(1, len(processor.extraction_inputs))
        self.assertIn("--- Page 3 ---", processor.extraction_inputs[0][1])
        self.assertIn("--- Page 8 ---", processor.extraction_inputs[0][1])

    def test_run_pdf_applies_registry_enum_validation_before_public_projection(self):
        processor = self._processor(
            [_page(1, "results dsRNA target gene mortality")],
            {"is_relevant": True, "category": "sigs", "reasoning": "unused"},
            [{
                "category": "sigs",
                "target_pest": "Pest A",
                "target_gene": "CHS1",
                "rna_type": "DSRNA",
                "knockdown_efficiency": "significant reduction",
                "relative_mrna_level": "38% of control",
            }],
        )

        result = processor.run_pdf("paper.pdf")
        record = result.internal_result["db_projections"][0]["record"]

        self.assertEqual("dsRNA", record["RNA Type"])
        self.assertEqual("38% of control", record["Relative mRNA Level"])
        self.assertNotIn("Knockdown Efficiency", record)

    def test_frozen_eligibility_skips_remote_judge_and_preserves_candidate_order(self):
        processor = self._processor(
            [_page(1, "Two intended RNAi target treatments were reported.")],
            {"is_relevant": True, "category": "sigs", "reasoning": "unused"},
            [
                {
                    "category": "sigs",
                    "target_pest": "Species A",
                    "target_gene": "Gene A",
                },
                {
                    "category": "sigs",
                    "target_pest": "Species A",
                    "target_gene": "Gene B",
                },
            ],
        )
        processor.eligibility_mode = "frozen"

        def unexpected_judge_call(*_args, **_kwargs):
            raise AssertionError("eligibility judge must not run in frozen mode")

        processor._run_llm_json = unexpected_judge_call
        result = processor.run_pdf("paper.pdf")

        published_genes = [
            item["record"]["Target Gene"]
            for item in result.public_result["display_records"]
        ]
        self.assertEqual(["Gene A", "Gene B"], published_genes)
        eligibility = result.internal_result["diagnostics"]["extraction"]["eligibility"]
        self.assertEqual("frozen", eligibility["mode"])
        self.assertEqual(2, eligibility["input_count"])
        self.assertEqual(2, eligibility["published_without_judge_count"])
        self.assertEqual(0, eligibility["accepted_count"])
        self.assertEqual(0, eligibility["rejected_count"])
        self.assertEqual(0, eligibility["uncertain_count"])
        self.assertEqual([], eligibility["windows"])
        self.assertEqual(
            0,
            result.public_result["summary"]["eligibility_uncertain_count"],
        )

    def test_judge_mode_uses_source_grounded_decisions_and_hides_internal_metadata(self):
        source = (
            "Larvae received dsTaRy as the intended RNAi treatment. "
            "Water-only larvae served as the negative control."
        )
        processor = self._processor(
            [_page(1, source)],
            {"is_relevant": True, "category": "sigs", "reasoning": "unused"},
            [
                {
                    "category": "sigs",
                    "target_pest": "Tuta absoluta",
                    "target_gene": "TaRy",
                    "pest_developmental_stage": "1st instar larvae",
                    "gene_type": "ion channel",
                },
                {
                    "category": "sigs",
                    "target_pest": "Tuta absoluta",
                    "target_gene": "water",
                },
            ],
        )
        processor.eligibility_mode = "judge"

        def judge_call(messages, **_kwargs):
            self.assertIn("independent AI Reader eligibility judge", messages[0]["content"])
            return {
                "decisions": [
                    {
                        "candidate_id": "w001-r001",
                        "decision": "eligible",
                        "role": "intended_target",
                        "reason_code": "explicit_target_treatment",
                        "source_quote": (
                            "Larvae received dsTaRy as the intended RNAi treatment."
                        ),
                    },
                    {
                        "candidate_id": "w001-r002",
                        "decision": "ineligible",
                        "role": "water_control",
                        "reason_code": "explicit_water_control",
                        "source_quote": (
                            "Water-only larvae served as the negative control."
                        ),
                    },
                ]
            }

        processor._run_llm_json = judge_call
        result = processor.run_pdf("paper.pdf")

        self.assertEqual(1, len(result.public_result["display_records"]))
        published = result.public_result["display_records"][0]["record"]
        self.assertEqual(
            "Larva/Nymph (1st instar)",
            published["Pest Developmental Stage"],
        )
        self.assertNotIn("Gene Type", published)
        public_text = str(result.public_result)
        self.assertNotIn("candidate_id", public_text)
        self.assertNotIn("source_quote", public_text)
        eligibility = result.internal_result["diagnostics"]["extraction"]["eligibility"]
        self.assertEqual("judge", eligibility["mode"])
        self.assertEqual(1, eligibility["accepted_count"])
        self.assertEqual(1, eligibility["rejected_count"])
        self.assertEqual(0, eligibility["uncertain_count"])
        self.assertEqual(0, eligibility["published_without_judge_count"])
        fields = result.internal_result["diagnostics"]["extraction"]["fields"]
        self.assertEqual(1, fields["rejected_count"])
        self.assertEqual("w001-r001", fields["rejections"][0]["candidate_id"])
        self.assertEqual("Gene Type", fields["rejections"][0]["field"])
        self.assertEqual("field_suspended", fields["rejections"][0]["reason"])

    def test_judge_mode_publishes_uncertain_candidates_with_review_required(self):
        source = "The purpose of this RNA exposure could not be determined."
        processor = self._processor(
            [_page(1, source)],
            {"is_relevant": True, "category": "sigs", "reasoning": "unused"},
            [{"category": "sigs", "target_pest": "Species A", "target_gene": "Gene A"}],
        )
        processor.eligibility_mode = "judge"
        processor._run_llm_json = lambda messages, **_kwargs: {
            "decisions": [
                {
                    "candidate_id": "w001-r001",
                    "decision": "uncertain",
                    "role": "uncertain",
                    "reason_code": "insufficient_role_context",
                    "source_quote": source,
                }
            ]
        }

        result = processor.run_pdf("paper.pdf")

        self.assertEqual(1, len(result.public_result["display_records"]))
        self.assertTrue(result.public_result["summary"]["review_required"])
        self.assertEqual(1, result.public_result["summary"]["eligibility_uncertain_count"])
        eligibility = result.internal_result["diagnostics"]["extraction"]["eligibility"]
        self.assertEqual(1, eligibility["uncertain_count"])

    def test_long_article_is_not_truncated_and_references_are_not_sent(self):
        body = ("methods and results dsRNA treatment. " * 1400) + "FINAL_BODY_MARKER"
        pages = [
            _page(1, body),
            _page(2, "References\nSHOULD_NOT_REACH_MODEL"),
        ]
        processor = self._processor(
            pages,
            {"is_relevant": True, "category": "sigs", "reasoning": "unused"},
            [{"category": "sigs", "target_pest": "Pest A", "target_gene": "CHS1"}],
        )

        result = processor.run_pdf("paper.pdf")

        payload = "\n".join(text for _categories, text in processor.extraction_inputs)
        self.assertGreater(len(processor.extraction_inputs), 1)
        self.assertIn("FINAL_BODY_MARKER", payload)
        self.assertNotIn("SHOULD_NOT_REACH_MODEL", payload)
        self.assertEqual(
            "full-coverage-token-windows-v1",
            result.internal_result["diagnostics"]["extraction"]["extraction_strategy"],
        )
        self.assertEqual(
            "references",
            result.internal_result["diagnostics"]["extraction"]["excluded_sections"][0]["reason"],
        )

    def test_extract_records_repairs_top_level_json_array_once(self):
        processor = AIArticleSearchProcessor.__new__(AIArticleSearchProcessor)
        responses = iter([
            [{"target_gene": "CHS1", "category": "sigs"}],
            {"status": "success", "records": [{"target_gene": "CHS1", "category": "sigs"}], "reason": None},
        ])
        calls = []
        def run(messages, **_kwargs):
            calls.append(messages)
            return next(responses)
        processor._run_llm_json = run

        records = processor.extract_records(["sigs"], "evidence")

        self.assertEqual("CHS1", records[0]["target_gene"])
        self.assertEqual(2, len(calls))
        self.assertTrue(processor._last_extraction_diagnostic["repair_attempted"])
        self.assertEqual("array", processor._last_extraction_diagnostic["initial_response_shape"])

    def test_schema_repair_reuses_full_extraction_policy(self):
        processor = AIArticleSearchProcessor.__new__(AIArticleSearchProcessor)
        responses = iter([
            [{"target_gene": "CHS1", "category": "sigs"}],
            {
                "status": "success",
                "records": [{"target_gene": "CHS1", "category": "sigs"}],
                "reason": None,
            },
        ])
        calls = []

        def run(messages, **_kwargs):
            calls.append(messages)
            return next(responses)

        processor._run_llm_json = run
        processor.extract_records(["sigs"], "evidence")

        repair_system = calls[1][0]["content"].lower()
        self.assertIn("intended target", repair_system)
        self.assertIn("positive control", repair_system)
        self.assertIn("knockdown efficiency", repair_system)
        self.assertIn("fields allowed for every category", repair_system)

    def test_extract_records_raises_when_schema_repair_is_still_invalid(self):
        processor = AIArticleSearchProcessor.__new__(AIArticleSearchProcessor)
        processor._run_llm_json = lambda *args, **kwargs: [{"target_gene": "CHS1"}]

        with self.assertRaisesRegex(ExtractionSchemaError, "top-level object"):
            processor.extract_records(["sigs"], "evidence")

        self.assertEqual("schema_invalid", processor._last_extraction_diagnostic["status"])
        self.assertTrue(processor._last_extraction_diagnostic["repair_attempted"])

    def test_extract_records_rejects_unknown_and_single_candidate_shapes(self):
        invalid_results = [
            {"evidence_candidates": [{"target_gene": "CHS1"}]},
            {"target_gene": "CHS1", "category": "sigs"},
            {"records": []},
            {"status": "success", "records": [{"target_gene": "CHS1"}], "reason": None,
             "evidence_candidates": []},
        ]
        for result in invalid_results:
            with self.subTest(result=result):
                processor = AIArticleSearchProcessor.__new__(AIArticleSearchProcessor)
                processor._run_llm_json = lambda *args, _result=result, **kwargs: _result
                with self.assertRaises(ExtractionSchemaError):
                    processor.extract_records(["sigs"], "evidence")

    def test_extract_records_requires_explicit_no_evidence(self):
        processor = AIArticleSearchProcessor.__new__(AIArticleSearchProcessor)
        processor._run_llm_json = lambda *args, **kwargs: {
            "status": "no_evidence", "records": [], "reason": "No RNA treatment was reported."
        }

        records = processor.extract_records(["sigs"], "evidence")

        self.assertEqual([], records)
        self.assertEqual("no_evidence", processor._last_extraction_diagnostic["status"])
        self.assertEqual(0, processor._last_extraction_diagnostic["candidate_count"])

    def test_extract_records_keeps_evidence_quotes_separate_from_semantic_values(self):
        processor = AIArticleSearchProcessor.__new__(AIArticleSearchProcessor)
        processor._run_llm_json = lambda *args, **kwargs: {
            "status": "success", "reason": None, "records": [{
                "category": "sigs", "source_pages": [1],
                "evidence": {
                    "target_pest": "Tuta absoluta", "target_gene": "V-ATPase", "rna_type": "dsRNA",
                },
                "target_pest": "T. absoluta", "target_gene": "VATP", "rna_type": "dsRNA",
            }]
        }

        records = processor.extract_records(["sigs"], "evidence")

        self.assertEqual("T. absoluta", records[0]["target_pest"])
        self.assertEqual("VATP", records[0]["target_gene"])
        self.assertEqual("dsRNA", records[0]["rna_type"])
        self.assertEqual("Tuta absoluta", records[0]["evidence"]["target_pest"])

    def test_quote_only_field_does_not_become_a_semantic_value(self):
        processor = AIArticleSearchProcessor.__new__(AIArticleSearchProcessor)
        processor._run_llm_json = lambda *args, **kwargs: {
            "status": "success", "reason": None, "records": [{
                "category": "sigs", "target_gene": "AK", "source_pages": [1],
                "evidence": {
                    "target_gene": "The dsRNA targeting arginine kinase (AK) reduced expression.",
                    "dosage": "Larvae received 1.5 micrograms per day.",
                },
            }],
        }

        records = processor.extract_records(["sigs"], "evidence")

        self.assertEqual("AK", records[0]["target_gene"])
        self.assertNotIn("dosage", records[0])

    def test_legacy_recovery_flag_does_not_restore_removed_output_contract(self):
        processor = AIArticleSearchProcessor.__new__(AIArticleSearchProcessor)
        captured = []
        def run(messages, **_kwargs):
            captured.extend(messages)
            return {"status": "no_evidence", "records": [], "reason": "No supported identity."}
        processor._run_llm_json = run

        processor.extract_records(["sigs"], "evidence", recovery_mode=True)

        self.assertNotIn("EMPTY-RESULT RECOVERY", captured[0]["content"])
        self.assertNotIn("source page", captured[0]["content"].casefold())
        self.assertNotIn("arm/group", captured[0]["content"].casefold())


if __name__ == "__main__":
    unittest.main()
