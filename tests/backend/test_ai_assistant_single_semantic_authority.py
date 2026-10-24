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
    RequirementScope,
    Task,
    TaskRequirementContract,
    ToolIntent,
)


def catalog() -> EvidenceCatalog:
    return EvidenceCatalog(
        table_columns={
            table: [str(item["key"]) for item in columns]
            for table, columns in _SEARCH_COLUMN_TEMPLATES.items()
        },
        strict_registry=False,
    )


def compile_for(task: Task, intent: ToolIntent):
    return ToolCallCompiler(catalog()).compile_intent(
        intent,
        tasks={task.id: task},
        evidence=[],
        intent_evidence_ids={},
    )


class SingleSemanticAuthorityTests(unittest.TestCase):
    def test_requirement_scope_is_projected_without_literal_tool_scope(self):
        task = Task(
            id="q1",
            question="Show records for Plutella xylostella.",
            goal="Return records.",
            requirements=TaskRequirementContract(
                answer_requirements=(
                    AnswerRequirement(
                        kind="record_set",
                        scope=(
                            RequirementScope(
                                field_concept="target_pest",
                                operator="eq",
                                value="Plutella xylostella",
                            ),
                        ),
                    ),
                ),
            ),
        )
        result = compile_for(
            task,
            ToolIntent(
                id="rows",
                task_id="q1",
                tool="rows_by_filters",
            ),
        )

        self.assertTrue(result.allowed, result)
        self.assertEqual(
            "Plutella xylostella",
            result.call.params["scope"][0]["value"],
        )

    def test_literal_tool_scope_without_requirement_scope_is_rejected(self):
        task = Task(
            id="q1",
            question="Show records.",
            goal="Return records.",
            requirements=TaskRequirementContract(
                answer_requirements=(AnswerRequirement(kind="record_set"),),
            ),
        )
        result = compile_for(
            task,
            ToolIntent(
                id="rows",
                task_id="q1",
                tool="rows_by_filters",
                argument_intent={
                    "scope": [{
                        "field_concept": "target_pest",
                        "operator": "eq",
                        "value": "Plutella xylostella",
                    }],
                },
            ),
        )

        self.assertFalse(result.allowed)
        self.assertEqual("compiler_scope_not_in_requirement", result.reason_code)

    def test_comparison_scope_groups_are_the_only_literal_scope_source(self):
        task = Task(
            id="q1",
            question="Compare SIGS and HIGS counts.",
            goal="Return both counts.",
            requirements=TaskRequirementContract(
                answer_requirements=(
                    AnswerRequirement(
                        kind="comparison",
                        scope_groups=(
                            (
                                RequirementScope(
                                    field_concept="rna_type",
                                    operator="eq",
                                    value="dsRNA",
                                ),
                            ),
                            (
                                RequirementScope(
                                    field_concept="rna_type",
                                    operator="eq",
                                    value="siRNA",
                                ),
                            ),
                        ),
                    ),
                ),
            ),
        )
        result = compile_for(
            task,
            ToolIntent(
                id="compare",
                task_id="q1",
                tool="compare_count_between_scopes",
            ),
        )

        self.assertTrue(result.allowed, result)
        self.assertEqual(2, len(result.call.params["scopes"]))
        self.assertEqual("dsRNA", result.call.params["scopes"][0][0]["value"])
        self.assertEqual("siRNA", result.call.params["scopes"][1][0]["value"])

    def test_single_source_set_derives_table_group(self):
        task = Task(
            id="q1",
            question="Count SIGS records.",
            goal="Return the SIGS count.",
            requirements=TaskRequirementContract(
                answer_requirements=(
                    AnswerRequirement(
                        kind="count",
                        source_sets=("SIGS",),
                    ),
                ),
            ),
        )
        result = compile_for(
            task,
            ToolIntent(
                id="count",
                task_id="q1",
                tool="count_records",
            ),
        )

        self.assertTrue(result.allowed, result)
        self.assertEqual(
            "spray_induced_records",
            result.call.params["table_group"],
        )

    def test_nondefault_tool_table_group_requires_a_source_set(self):
        task = Task(
            id="q1",
            question="Count records.",
            goal="Return a count.",
            requirements=TaskRequirementContract(
                answer_requirements=(AnswerRequirement(kind="count"),),
            ),
        )
        result = compile_for(
            task,
            ToolIntent(
                id="count",
                task_id="q1",
                tool="count_records",
                argument_intent={"table_group": "SIGS"},
            ),
        )

        self.assertFalse(result.allowed)
        self.assertEqual(
            "compiler_source_not_in_requirement",
            result.reason_code,
        )

    def test_required_search_field_cannot_exist_only_in_tool_arguments(self):
        task = Task(
            id="q1",
            question="Find mortality wording.",
            goal="Return matching text.",
            requirements=TaskRequirementContract(
                answer_requirements=(
                    AnswerRequirement(kind="field_values"),
                ),
            ),
        )
        result = compile_for(
            task,
            ToolIntent(
                id="text",
                task_id="q1",
                tool="text_field_search",
                argument_intent={
                    "field_concept": "phenotypic_result",
                    "query": "mortality",
                },
            ),
        )

        self.assertFalse(result.allowed)
        self.assertEqual(
            "compiler_missing_task_field_contract",
            result.reason_code,
        )

    def test_grounding_field_is_derived_from_requirement_scope(self):
        task = Task(
            id="q1",
            question="Show records for Pxwhite.",
            goal="Return matching records.",
            requirements=TaskRequirementContract(
                answer_requirements=(
                    AnswerRequirement(
                        kind="record_set",
                        scope=(
                            RequirementScope(
                                field_concept="target_gene",
                                operator="eq",
                                value="Pxwhite",
                            ),
                        ),
                    ),
                ),
            ),
        )
        result = compile_for(
            task,
            ToolIntent(
                id="lookup",
                task_id="q1",
                tool="gene_value_search",
                argument_intent={"query": "Pxwhite"},
            ),
        )

        self.assertTrue(result.allowed, result)
        self.assertEqual("target_gene", result.call.params["field_concept"])


if __name__ == "__main__":
    unittest.main()
