from __future__ import annotations

import json
import copy
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch


BACKEND_DIR = Path(__file__).resolve().parents[1]
ROOT_DIR = BACKEND_DIR.parents[0]
sys.path.insert(0, str(BACKEND_DIR))

from services.capability_router import CapabilityRouter
from services.clarification_gate import ClarificationGate
from services.hybrid_retriever import HybridRetriever, IntentRoute
from services import ai_service
from services.plan_skeleton_builder import PlanSkeletonBuilder
from services.query_shape_resolver import Operation
from services.scope_resolver import DEFAULT_RESEARCH_TABLES
from services.trusted_slot_binder import TrustedSlotBinder

def _get_ai_response(messages, session_key="default", plan_only=False):
    """Collect final result from run_ai_pipeline (replaces deleted get_ai_response)."""
    result = None
    for event in ai_service.run_ai_pipeline(messages, session_key, plan_only):
        if event.get("type") == "result":
            result = event.get("data")
    return result or {"intent": "chat_qa", "mode": "error", "content": "No response generated.", "sources": []}



CASES_PATH = ROOT_DIR / "docs" / "query_test" / "simple_conflict_probe_cases.json"


def _load_cases() -> list[dict]:
    return json.loads(CASES_PATH.read_text(encoding="utf-8"))


def _typed_plan(query: str, hints: dict | None = None):
    retriever = HybridRetriever()
    router = CapabilityRouter()
    binder = TrustedSlotBinder()
    builder = PlanSkeletonBuilder()
    clarifier = ClarificationGate()

    hints = copy.deepcopy(hints or {})
    extracted = retriever.extract_hints(query)
    extracted.update(hints)
    capability = router.route(query, extracted)
    bound_slots = binder.bind(query, extracted, capability)

    extracted["capability_result"] = capability
    extracted["bound_slots"] = bound_slots
    if bound_slots.trusted_species:
        primary_species = list(bound_slots.trusted_species[:1])
        extracted.setdefault("entity_hints", {})["species_candidates"] = primary_species
        extracted["entity_hints"]["resolved_entities"] = primary_species
    else:
        extracted.setdefault("entity_hints", {})["species_candidates"] = []
        extracted["entity_hints"]["resolved_entities"] = []

    skeleton = builder.build(query, extracted)
    decision = clarifier.evaluate(query, skeleton, extracted)
    return capability, bound_slots, skeleton, skeleton.to_plan_dict(), decision


class SimpleConflictProbeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = _load_cases()

    def test_case_count(self):
        self.assertEqual(100, len(self.cases))

    def test_simple_conflict_probes(self):
        for case in self.cases:
            with self.subTest(case=case["id"], group=case["group"], question=case["question"]):
                capability, bound_slots, skeleton, plan, decision = _typed_plan(
                    case["question"],
                    case.get("hints"),
                )

                expected_capability = case.get("expected_capability")
                if expected_capability and case["group"] not in {"product_help", "negative_entity_pollution", "clarification_ambiguity"}:
                    self.assertEqual(expected_capability, capability.capability)

                expected_tool = case.get("expected_tool")
                if expected_tool:
                    self.assertEqual(expected_tool, plan["tool"])

                expected_tables = case.get("expected_tables")
                if expected_tables is not None:
                    self.assertEqual(expected_tables, plan["tables"])

                expected_table = case.get("expected_table")
                if expected_table:
                    self.assertEqual([expected_table], plan["tables"])

                expected_select_contains = case.get("expected_select_contains") or []
                for column in expected_select_contains:
                    self.assertIn(column, plan["select"])

                expected_intent = case.get("expected_intent")
                if expected_intent == "navigate":
                    self.assertEqual(IntentRoute.NAVIGATE, HybridRetriever().route_intent(case["question"])[0])

                if case["group"] == "negative_entity_pollution":
                    hints = HybridRetriever().extract_hints(case["question"])
                    species = hints.get("entity_hints", {}).get("species_candidates", [])
                    names = {item.get("canonical_name") for item in species}
                    for forbidden in case.get("forbidden_terms", []):
                        self.assertNotIn(forbidden, names)
                    self.assertFalse(decision.required)

                if case["group"] == "clarification_ambiguity":
                    manual_hints = case["hints"]
                    manual_decision = ClarificationGate().evaluate(
                        case["question"],
                        skeleton=type("Skeleton", (), {"operation": Operation.LIST, "tables": [], "filters": []})(),
                        hints=manual_hints,
                    )
                    self.assertTrue(manual_decision.required)
                    self.assertEqual(case["expected_reason_code"], manual_decision.reason_code)
                    self.assertEqual(case["expected_slot"], manual_decision.slot)
                    self.assertEqual("Target Pest", manual_decision.slot)

                if case["group"] == "concept_answer":
                    self.assertEqual(Operation.EXPLAIN.value, skeleton.operation.value)
                    self.assertEqual("answer", plan["tool"])
                    self.assertEqual([], plan["tables"])
                    self.assertFalse(decision.required)

                if case["group"] == "record_lookup":
                    self.assertEqual("sql_query", plan["tool"])
                    self.assertFalse(decision.required)

                if case["group"] == "evidence_lookup":
                    self.assertEqual(DEFAULT_RESEARCH_TABLES, plan["tables"])
                    self.assertIn("Reference", plan["select"])
                    self.assertFalse(decision.required)

                if case["group"] == "product_help":
                    retriever = Mock(
                        route_intent=Mock(return_value=(IntentRoute.HELP, {})),
                        extract_hints=Mock(return_value={}),
                        retrieve=Mock(return_value={"help_reference": "doc"}),
                    )
                    with patch("services.ai_service._api_config", return_value=("key", "base", "model")), \
                         patch("services.ai_service._components", return_value=(retriever, Mock(), Mock(), Mock(), Mock(), Mock(is_multi_task=Mock(return_value=False)), Mock(), Mock())), \
                         patch("services.ai_service._call_answer_llm", return_value="help answer"):
                        response = _get_ai_response([{"content": case["question"]}])
                    self.assertEqual("answer", response["mode"])
                    self.assertEqual("product_help", response["metadata"]["answer_mode"])
                    self.assertEqual("help answer", response["content"])

                if case["group"] == "frontend_navigation":
                    self.assertEqual("open_table", plan["tool"])
                    self.assertFalse(decision.required)

                if case["group"] == "aggregate_query":
                    self.assertEqual("sql_query", plan["tool"])
                    self.assertFalse(decision.required)

                self.assertIsNotNone(bound_slots)


if __name__ == "__main__":
    unittest.main()
