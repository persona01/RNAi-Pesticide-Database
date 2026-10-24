import unittest
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from services.ai_assistant.answer_packet import build_answer_packet, evidence_uses_from_judge
from services.ai_assistant.contracts import (
    AnswerPacket,
    AnswerRequirement,
    EvidenceItem,
    EvidenceLineage,
    EvidenceUse,
    ExecutableIntent,
    FactAtom,
    JudgeOutput,
    SemanticProvenance,
    Task,
    TaskRequirementContract,
    ToolCall,
    ToolIntent,
)
from services.ai_assistant.catalog import EvidenceCatalog
from services.ai_assistant.compiler import ToolCallCompiler
from services.ai_assistant.evidence_usage import build_evidence_roles
from schema_service import _SEARCH_COLUMN_TEMPLATES


def catalog():
    physical = {
        table: [str(item["key"]) for item in columns]
        for table, columns in _SEARCH_COLUMN_TEMPLATES.items()
    }
    return EvidenceCatalog(table_columns=physical, strict_registry=False)


class UnifiedEvidenceContractTests(unittest.TestCase):
    def test_referenced_value_search_has_intrinsic_binding_role(self):
        task = Task(
            id="q1",
            question="Normalize Pxwhite and return its records.",
            goal="Return matching records.",
            requirements=TaskRequirementContract(
                answer_requirements=(
                    AnswerRequirement(kind="record_set"),
                ),
            ),
        )
        value_search = ToolCall(
            id="lookup",
            task_id="q1",
            tool="gene_value_search",
            params={"query": "Pxwhite"},
        )
        rows = ToolCall(
            id="rows",
            task_id="q1",
            tool="rows_by_filters",
            params={
                "scope": [{
                    "field": "target_gene",
                    "operator": "equals",
                    "value_from_evidence": {
                        "evidence_id": "req:e1",
                        "path": "candidates.0.value",
                    },
                }]
            },
        )

        roles = build_evidence_roles(
            {"q1": task},
            (value_search, rows),
            {"lookup": "req:e1", "rows": "req:e2"},
        )

        self.assertEqual("binding_evidence", roles["lookup"])
        self.assertEqual("answer_evidence", roles["rows"])

    def test_referenced_canonical_mapping_can_bind_and_answer(self):
        task = Task(
            id="q1",
            question="Normalize Pxwhite and return its records.",
            goal="Return the canonical mapping and matching records.",
            requirements=TaskRequirementContract(
                answer_requirements=(
                    AnswerRequirement(
                        kind="canonical_mapping",
                        field_concepts=("target_gene",),
                    ),
                    AnswerRequirement(kind="record_set"),
                ),
            ),
        )
        lookup = ToolCall(
            id="lookup",
            task_id="q1",
            tool="gene_value_search",
            params={"field_concept": "target_gene", "query": "Pxwhite"},
        )
        rows = ToolCall(
            id="rows",
            task_id="q1",
            tool="rows_by_filters",
            params={
                "scope": [{
                    "field_concept": "target_gene",
                    "operator": "eq",
                    "value_from_evidence": {
                        "evidence_id": "req:e1",
                        "path": "candidates.0.value",
                    },
                }]
            },
        )

        roles = build_evidence_roles(
            {"q1": task},
            (lookup, rows),
            {"lookup": "req:e1", "rows": "req:e2"},
        )

        self.assertEqual("binding_and_answer_evidence", roles["lookup"])

    def test_standalone_canonical_lookup_has_intrinsic_answer_role(self):
        task = Task(
            id="q1",
            question="What canonical gene does Pxwhite map to?",
            goal="Return the canonical mapping.",
            requirements=TaskRequirementContract(
                answer_requirements=(
                    AnswerRequirement(kind="canonical_mapping"),
                ),
            ),
        )
        value_search = ToolCall(
            id="lookup",
            task_id="q1",
            tool="gene_value_search",
            params={"query": "Pxwhite"},
        )

        roles = build_evidence_roles(
            {"q1": task},
            (value_search,),
            {"lookup": "req:e1"},
        )

        self.assertEqual("answer_evidence", roles["lookup"])

    def test_executable_intent_keeps_call_and_provenance(self):
        executable = ExecutableIntent(
            call=ToolCall(
                id="ti1",
                task_id="q1",
                tool="count_records",
                params={"table_group": "sigs_only"},
            ),
            provenance=SemanticProvenance(
                task_id="q1",
                operation="count",
                field_scope_mode="operation_only",
                table_group="sigs_only",
            ),
        )
        self.assertEqual("sigs_only", executable.call.params["table_group"])
        self.assertEqual("sigs_only", executable.provenance.table_group)

    def test_answer_packet_uses_fact_atoms_and_evidence_uses_as_single_view(self):
        task = Task(
            id="q1",
            question="How many records are there?",
            goal="Report the total.",
            requirements=TaskRequirementContract(
                answer_requirements=(
                    AnswerRequirement(kind="count"),
                ),
            ),
        )
        evidence = EvidenceItem(
            id="e1",
            round=1,
            kind="content_evidence",
            status="ok",
            tool="count_records",
            summary="7477 records",
            facts={"total": 7477},
            lineage=EvidenceLineage(task_id="q1", tool_call_id="ti1"),
        )
        packet = build_answer_packet(
            question=task.question,
            tasks={"q1": task},
            evidence=[evidence],
            uses=[
                EvidenceUse(
                    evidence_id="e1",
                    task_id="q1",
                    role="answer",
                    disposition="accepted",
                )
            ],
            limitations=(),
        )
        self.assertIsInstance(packet, AnswerPacket)
        self.assertEqual(1, len(packet.facts))
        self.assertEqual(
            FactAtom(
                id="e1:total",
                evidence_id="e1",
                task_id="q1",
                kind="total_count",
                value=7477,
            ),
            packet.facts[0],
        )
        payload = packet.model_dump(mode="json")
        self.assertNotIn("accepted_evidence", payload)
        self.assertNotIn("evidence_bundle", payload)

    def test_task_incompleteness_does_not_relabel_accepted_evidence_as_partial(self):
        source = EvidenceItem(
            id="e1",
            round=1,
            kind="content_evidence",
            status="ok",
            tool="count_records",
            summary="5 matching records",
            facts={"total": 5},
            lineage=EvidenceLineage(task_id="q1", tool_call_id="count"),
        )
        judge = JudgeOutput.model_validate({
            "tasks": [{
                "task_id": "q1",
                "enough": False,
                "accepted_evidence_ids": ["e1"],
                "missing_question_parts": ["phenotypic result"],
            }],
        })

        uses = evidence_uses_from_judge([source], judge)

        self.assertEqual("accepted", uses[0].disposition)

    def test_judge_rejection_is_the_single_rejected_disposition(self):
        source = EvidenceItem(
            id="e1",
            round=1,
            kind="content_evidence",
            status="ok",
            tool="count_records",
            summary="5 records in the wrong scope",
            facts={"total": 5},
            lineage=EvidenceLineage(task_id="q1", tool_call_id="count"),
        )
        judge = JudgeOutput.model_validate({
            "tasks": [{
                "task_id": "q1",
                "enough": False,
                "accepted_evidence_ids": [],
                "rejected_evidence": [{
                    "evidence_id": "e1",
                    "reason_code": "scope_mismatch",
                }],
                "missing_question_parts": ["requested scope"],
            }],
        })

        uses = evidence_uses_from_judge([source], judge)

        self.assertEqual("rejected", uses[0].disposition)
        self.assertEqual(("scope_mismatch",), uses[0].reason_codes)

    def test_binding_use_cannot_be_accepted_as_answer(self):
        with self.assertRaises(ValueError):
            EvidenceUse(
                evidence_id="e1",
                task_id="q1",
                role="binding",
                disposition="accepted",
            )

    def test_executable_intent_requires_semantic_provenance(self):
        with self.assertRaises(ValueError):
            ExecutableIntent.model_validate(
                {
                    "call": {
                        "id": "ti1",
                        "task_id": "q1",
                        "tool": "count_records",
                        "params": {},
                    },
                }
            )

    def test_compiler_emits_atomic_executable_intent(self):
        task = Task(
            id="q1",
            question="How many records are there?",
            goal="Report the total.",
            requirements=TaskRequirementContract(
                answer_requirements=(
                    AnswerRequirement(kind="count"),
                ),
            ),
        )
        result = ToolCallCompiler(catalog()).compile_intent(
            ToolIntent(
                id="ti1",
                task_id="q1",
                tool="count_records",
            ),
            tasks={"q1": task},
            evidence=[],
            intent_evidence_ids={},
        )
        self.assertTrue(result.allowed, result)
        self.assertEqual("count_records", result.executable_intent.call.tool)


if __name__ == "__main__":
    unittest.main()
