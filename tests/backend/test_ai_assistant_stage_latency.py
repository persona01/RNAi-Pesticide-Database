"""Planning/review speed settings must preserve facts and composition policy."""
import os
from copy import deepcopy
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

from services.ai_assistant.contracts import EvidenceItem, EvidenceLineage
from services.ai_assistant.evidence_projection import composer_facts, judge_facts, planner_evidence_summary
from services.ai_assistant.llm_gateway import LlmGateway


class Response:
    status_code = 200

    def raise_for_status(self):
        pass

    def json(self):
        return {"choices": [{"finish_reason": "stop", "message": {"content": '{"ok":true}'}}]}


class StageLatencyTests(unittest.TestCase):
    def payload(self, purpose, model="deepseek-v4-flash", report_mode=False):
        with (
            patch("services.ai_assistant.llm_gateway.get_llm_runtime_settings", return_value={
                "api_key": "test", "base_url": "https://test.invalid", "model": model,
            }),
            patch("services.ai_assistant.llm_gateway.post_chat_completions", return_value=Response()) as post,
        ):
            gateway = LlmGateway(retries=0)
            gateway.report_mode = report_mode
            gateway(purpose, [])
        return post.call_args.args[2]

    def test_planning_and_review_explicitly_disable_default_thinking(self):
        with patch.dict(os.environ):
            os.environ.pop("V16_PLANNER_THINKING", None)
            os.environ.pop("V16_JUDGE_THINKING", None)
            for purpose in ("planner", "judge"):
                self.assertEqual({"type": "disabled"}, self.payload(purpose)["thinking"])

    def test_composition_and_other_models_keep_existing_policy(self):
        self.assertNotIn("thinking", self.payload("composer", report_mode=True))
        self.assertEqual({"type": "disabled"}, self.payload("composer")["thinking"])
        self.assertNotIn("thinking", self.payload("planner", "other-provider"))

    def test_review_thinking_can_be_restored_explicitly(self):
        with patch.dict(os.environ, {"V16_JUDGE_THINKING": "enabled"}):
            self.assertEqual({"type": "enabled"}, self.payload("judge")["thinking"])

    def test_review_retains_every_row_and_all_original_scientific_metadata(self):
        rows = [{"evidence_unit_id": f"unit:{i}", "source_kind": "reader",
                 "data": {"dosage": "10 ng", "duration": "72 h", "phenotypic_result": "mortality 51%"},
                 "conditions": [{"temperature": "25 C"}], "limitations": ["control not reported"],
                 "validation_status": "unverified", "source_locators": [{"page": i}],
                 "material_ids": ["m1"]} for i in range(16)]
        item = EvidenceItem(id="e1", round=1, kind="content_evidence", status="ok",
                            tool="material_evidence_query", summary="sixteen experimental records",
                            facts={"rows": rows, "total_count": 16},
                            lineage=EvidenceLineage(task_id="t1", tool_call_id="c1"))
        original = deepcopy(item.facts["rows"])
        projected = judge_facts(item)
        self.assertEqual(original, projected["rows"])
        self.assertNotIn("unit_metadata", projected)
        self.assertEqual(16, len(composer_facts(item)["unit_metadata"]))
        preview = planner_evidence_summary(item)["preview_values"]
        self.assertEqual(rows[0]["data"], preview[0]["data"])
        self.assertEqual("unit:0", preview[0]["evidence_unit_id"])
        self.assertEqual(original, item.facts["rows"])


if __name__ == "__main__":
    unittest.main()
