from __future__ import annotations

import sys
import time
import unittest
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from services.contracts.evidence_v15 import EvidenceItem, EvidenceLineage, EvidenceSource, ToolRequest  # noqa: E402
from services.evidence_workflow_v15 import (  # noqa: E402
    EvidenceToolExecutor,
    EvidenceWorkflow,
    EvidenceWorkflowError,
    SchemaNormalizer,
    ToolGate,
    WorkflowBudget,
)


class FakeSchema:
    def all_tables(self):
        return ["higs"]

    def columns_for_table(self, table):
        return ["ID", "Target Pest", "Target Gene", "Reference"] if table == "higs" else []

    def resolve_column(self, name, table=None):
        aliases = {"target pest": "Target Pest", "target gene": "Target Gene"}
        return aliases.get(str(name).strip().lower())


class FakeExecutor(EvidenceToolExecutor):
    def __init__(self):
        pass

    def execute(self, request, grounding, *, request_id, round_number, evidence_id, changes, timeout_seconds=15.0):
        return EvidenceItem(
            id=evidence_id,
            round=round_number,
            tool_request_id=request.id,
            tool=request.tool,
            kind="content_evidence",
            status="ok",
            summary="Found one matching HIGS row.",
            claims=("Observed row: Target Pest=Spodoptera exigua.",),
            source=EvidenceSource(type="database", tables=("higs",), columns=("Target Pest",)),
            payload={"rows": [{"Target Pest": "Spodoptera exigua"}], "row_count": 1},
            lineage=EvidenceLineage(
                tool_request_id=request.id,
                grounding_id=grounding.id,
                normalization_changes=changes,
            ),
        )


class ScriptedLlm:
    def __init__(self, *, accept_error=False, composer_uses_error=False):
        self.accept_error = accept_error
        self.composer_uses_error = composer_uses_error
        self.composer_context = ""

    def __call__(self, purpose, messages):
        if purpose == "planner":
            return {
                "plan": {
                    "tool_requests": [
                        {"id": "t1", "tool": "sample_rows", "intent": "Find matching HIGS rows", "params": {"limit": 5}}
                    ]
                },
                "schema_grounding": [
                    {
                        "id": "g1",
                        "tool_request_id": "t1",
                        "tables": ["HIGS"],
                        "bindings": [
                            {
                                "surface": "Spodoptera exigua",
                                "source_span": "Spodoptera exigua",
                                "role": "filter_constraint",
                                "column": "target pest",
                                "operator": "equals",
                                "value": " Spodoptera exigua ",
                                "confidence": 0.9,
                            }
                        ],
                        "uncertainties": [],
                    }
                ],
            }
        if purpose == "judge":
            return {
                "enough": True,
                "accepted_evidence_ids": ["e1"],
                "rejected_evidence": [],
                "missing_aspects": [],
                "stop_reason": "judge_enough",
            }
        self.composer_context = messages[-1]["content"]
        return {
            "answer": "One matching HIGS record was found.",
            "used_evidence_ids": ["e2" if self.composer_uses_error else "e1"],
            "limitations": [],
            "confidence": "high",
            "needs_clarification": False,
            "clarification_question": "",
        }


class EvidenceWorkflowV15Tests(unittest.TestCase):
    def test_normalizer_only_changes_representation(self):
        llm = ScriptedLlm()
        workflow = EvidenceWorkflow(
            llm_call=llm,
            schema_index=FakeSchema(),
            tool_executor=FakeExecutor(),
        )

        result = workflow.run("Show HIGS records for Spodoptera exigua", request_id="r1")

        self.assertEqual("answer", result.terminal)
        self.assertEqual(("e1",), result.answer.used_evidence_ids)
        changes = result.evidence[0].lineage.normalization_changes
        self.assertEqual({"table_casing", "column_alias", "operator_alias", "trim"}, {item.type for item in changes})

    def test_tool_gate_rejects_duplicates_without_semantic_rewrite(self):
        gate = ToolGate()
        request = ToolRequest(id="t1", tool="entity_search", intent="search", params={"query": "x"})
        budget = WorkflowBudget()
        allowed, _, fingerprint = gate.check(
            request, round_number=1, round_calls=0, total_calls=0, seen_fingerprints=set(), budget=budget
        )
        duplicate, reason, _ = gate.check(
            request, round_number=1, round_calls=1, total_calls=1, seen_fingerprints={fingerprint}, budget=budget
        )

        self.assertTrue(allowed)
        self.assertFalse(duplicate)
        self.assertEqual("duplicate_call", reason)

    def test_tool_timeout_becomes_error_evidence(self):
        class SlowExecutor(EvidenceToolExecutor):
            def __init__(self):
                pass

            def _execute_payload(self, request, grounding, *, request_id):
                time.sleep(0.2)
                return {"candidates": [{"name": "late"}]}, EvidenceSource(type="index")

        request = ToolRequest(id="t1", tool="entity_search", intent="search", params={})
        item = SlowExecutor().execute(
            request,
            None,
            request_id="r1",
            round_number=1,
            evidence_id="e1",
            changes=(),
            timeout_seconds=0.01,
        )

        self.assertEqual("tool_error_evidence", item.kind)
        self.assertIn("tool timeout", item.summary)

    def test_judge_cannot_accept_schema_error_evidence(self):
        class InvalidSchema(FakeSchema):
            def columns_for_table(self, table):
                return ["ID"]

        workflow = EvidenceWorkflow(
            llm_call=ScriptedLlm(accept_error=True),
            schema_index=InvalidSchema(),
            tool_executor=FakeExecutor(),
        )

        with self.assertRaisesRegex(EvidenceWorkflowError, "accepted error evidence"):
            workflow.run("Show HIGS records for Spodoptera exigua")

    def test_composer_cannot_cite_unaccepted_evidence(self):
        workflow = EvidenceWorkflow(
            llm_call=ScriptedLlm(composer_uses_error=True),
            schema_index=FakeSchema(),
            tool_executor=FakeExecutor(),
        )

        with self.assertRaisesRegex(EvidenceWorkflowError, "outside the accepted content set"):
            workflow.run("Show HIGS records for Spodoptera exigua")

    def test_composer_receives_only_accepted_content_evidence(self):
        llm = ScriptedLlm()
        workflow = EvidenceWorkflow(
            llm_call=llm,
            schema_index=FakeSchema(),
            tool_executor=FakeExecutor(),
        )

        workflow.run("Show HIGS records for Spodoptera exigua")

        self.assertIn("accepted_content_evidence", llm.composer_context)
        self.assertNotIn("schema_error_evidence", llm.composer_context)
        self.assertNotIn("tool_error_evidence", llm.composer_context)


if __name__ == "__main__":
    unittest.main()
