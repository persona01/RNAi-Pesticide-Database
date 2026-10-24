import sys
import unittest
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from schema_service import _SEARCH_COLUMN_TEMPLATES  # noqa: E402
from services.ai_assistant.catalog import EvidenceCatalog  # noqa: E402
from services.ai_assistant.compiler import ToolCallCompiler  # noqa: E402
from services.ai_assistant.contracts import (  # noqa: E402
    AnswerRequirement,
    Task,
    TaskRequirementContract,
    ToolIntent,
)
from services.ai_assistant.planner import Planner  # noqa: E402


def catalog() -> EvidenceCatalog:
    physical = {
        table: [str(item["key"]) for item in columns]
        for table, columns in _SEARCH_COLUMN_TEMPLATES.items()
    }
    return EvidenceCatalog(table_columns=physical, strict_registry=False)


def task(
    task_id: str = "q1",
    *,
    question: str = "Find mortality evidence.",
    field: str = "phenotypic_result",
) -> Task:
    return Task(
        id=task_id,
        question=question,
        goal="Return matching evidence.",
        requirements=TaskRequirementContract(
            answer_requirements=(
                AnswerRequirement(
                    kind="field_values",
                    field_concepts=(field,),
                    source_clause=question,
                ),
            ),
        ),
    )


def raw_task(
    task_id: str = "q1",
    *,
    question: str = "Find mortality evidence.",
    field: str = "phenotypic_result",
) -> dict:
    return {
        "id": task_id,
        "question": question,
        "goal": "Return matching evidence.",
        "requirements": {
            "answer_requirements": [{
                "kind": "field_values",
                "field_concepts": [field],
                "source_clause": question,
            }],
        },
    }


class SingleFieldAuthorityTests(unittest.TestCase):
    def test_task_requirement_supplies_the_single_tool_field(self):
        current = task()
        intent = ToolIntent(
            id="ti1",
            task_id="q1",
            tool="text_field_search",
            argument_intent={"query": "mortality"},
        )

        result = ToolCallCompiler(catalog()).compile_intent(
            intent,
            tasks={"q1": current},
            evidence=[],
            intent_evidence_ids={},
        )

        self.assertTrue(result.allowed, result)
        self.assertEqual(
            "phenotypic_result",
            result.call.params["field_concept"],
        )

    def test_multitask_field_cannot_leak_from_another_task(self):
        task_one = task("q1", field="phenotypic_result")
        task_two = task(
            "q2",
            question="Return relative mRNA levels.",
            field="relative_mrna_level",
        )
        intent = ToolIntent.model_validate({
            "id": "ti1",
            "task_id": "q1",
            "tool": "text_field_search",
            "argument_intent": {
                "field_concepts": ["relative_mrna_level"],
                "query": "mortality",
            },
        })

        result = ToolCallCompiler(catalog()).compile_intent(
            intent,
            tasks={"q1": task_one, "q2": task_two},
            evidence=[],
            intent_evidence_ids={},
        )

        self.assertFalse(result.allowed)
        self.assertEqual("compiler_semantic_field_conflict", result.reason_code)

    def test_multitask_accepts_field_owned_by_current_task_without_mention_id(self):
        task_one = task("q1")
        task_two = task(
            "q2",
            question="Return relative mRNA levels.",
            field="relative_mrna_level",
        )
        intent = ToolIntent.model_validate({
            "id": "ti1",
            "task_id": "q1",
            "tool": "text_field_search",
            "argument_intent": {"query": "mortality"},
        })

        result = ToolCallCompiler(catalog()).compile_intent(
            intent,
            tasks={"q1": task_one, "q2": task_two},
            evidence=[],
            intent_evidence_ids={},
        )

        self.assertTrue(result.allowed, result)
        self.assertEqual(
            ("phenotypic_result",),
            result.semantic_provenance.resolved_fields,
        )

    def test_compiler_accepts_intent_without_internal_requirement_binding(self):
        current = Task(
            id="q1",
            question="Count all records.",
            goal="Return the record count.",
            requirements=TaskRequirementContract(
                answer_requirements=(AnswerRequirement(kind="count"),),
            ),
        )
        intent = ToolIntent(
            id="ti1",
            task_id="q1",
            tool="count_records",
            argument_intent={},
        )

        result = ToolCallCompiler(catalog()).compile_intent(
            intent,
            tasks={"q1": current},
            evidence=[],
            intent_evidence_ids={},
        )

        self.assertTrue(result.allowed, result)

    def test_planner_accepts_intent_without_internal_requirement_binding(self):
        raw = {
            "tasks": [{
                "id": "q1",
                "question": "Count all records.",
                "goal": "Return the record count.",
                "requirements": {
                    "answer_requirements": [{
                        "kind": "count",
                        "source_clause": "Count all records",
                    }],
                },
            }],
            "tool_intents": [{
                "id": "ti1",
                "task_id": "q1",
                "tool": "count_records",
                "argument_intent": {},
            }],
        }
        planner = Planner(
            lambda *_: raw,
            catalog().planner_compact_view(),
        )

        output, _ = planner.run({"question": "Count all records."})

        self.assertEqual("count_records", output.tool_intents[0].tool)

    def test_single_task_argument_field_needs_no_fabricated_mention(self):
        current = task(
            question="Find mortality in phenotypic results.",
        )
        intent = ToolIntent(
            id="ti1",
            task_id="q1",
            tool="text_field_search",
            argument_intent={
                "field_concepts": ["phenotypic_result"],
                "query": "mortality",
            },
        )

        result = ToolCallCompiler(catalog()).compile_intent(
            intent,
            tasks={"q1": current},
            evidence=[],
            intent_evidence_ids={},
        )

        self.assertTrue(result.allowed, result)
        self.assertEqual(
            ("phenotypic_result",),
            result.semantic_provenance.resolved_fields,
        )

    def test_planner_accepts_task_owned_field_without_duplicate_semantic_scope(self):
        raw = {
            "tasks": [raw_task()],
            "tool_intents": [{
                "id": "ti1",
                "task_id": "q1",
                "tool": "text_field_search",
                "argument_intent": {"query": "mortality"},
            }],
        }
        planner = Planner(
            lambda *_: raw,
            catalog().planner_compact_view(),
        )

        output, _ = planner.run({"question": raw["tasks"][0]["question"]})

        self.assertNotIn(
            "semantic",
            output.tool_intents[0].model_dump(mode="json"),
        )


if __name__ == "__main__":
    unittest.main()
