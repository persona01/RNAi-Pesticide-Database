from __future__ import annotations

import sys
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from schema_service import _SEARCH_COLUMN_TEMPLATES  # noqa: E402
from services.ai_assistant.catalog import EvidenceCatalog  # noqa: E402
from services.ai_assistant.compiler import ToolCallCompiler  # noqa: E402
from services.ai_assistant.contracts import (  # noqa: E402
    AnswerRequirement,
    EvidenceItem,
    EvidenceLineage,
    PlannerOutput,
    RequirementScope,
    StageContractError,
    Task,
    TaskRequirementContract,
    ToolIntent,
)
from services.ai_assistant.planner import Planner  # noqa: E402
from services.ai_assistant.workflow import (  # noqa: E402
    AssistantWorkflow,
    materialize_evidence_values,
)


def catalog() -> EvidenceCatalog:
    return EvidenceCatalog(
        table_columns={
            table: [str(item["key"]) for item in columns]
            for table, columns in _SEARCH_COLUMN_TEMPLATES.items()
        },
        strict_registry=False,
    )


def test_collection_output_requires_collection_input_and_materializes_completely():
    task = Task(
        id="q1",
        question="Count the vATPase family.",
        goal="Count all matching family records.",
        requirements=TaskRequirementContract(
            answer_requirements=(
                AnswerRequirement(
                    kind="count",
                    scope=(
                        RequirementScope(
                            field_concept="target_gene",
                            operator="eq",
                            value="vATPase",
                        ),
                    ),
                ),
            ),
        ),
    )
    lookup = ToolIntent(
        id="lookup",
        task_id="q1",
        tool="gene_value_search",
        argument_intent={"query": "vATPase", "limit": 100},
    )
    invalid_scalar_count = ToolIntent(
        id="scalar_count",
        task_id="q1",
        tool="count_by_field_value",
        argument_intent={
            "field_concept": "target_gene",
            "value_from": {
                "tool_intent_id": "lookup",
                "output": "canonical_values",
            },
        },
    )
    compiler = ToolCallCompiler(catalog())
    invalid = compiler.compile_intents(
        (lookup, invalid_scalar_count),
        tasks={"q1": task},
        evidence=[],
        intent_evidence_ids={"lookup": "req:e1", "scalar_count": "req:e2"},
    )

    assert invalid[0].allowed
    assert not invalid[1].allowed
    assert invalid[1].reason_code == "compiler_value_cardinality_mismatch"

    collection_count = ToolIntent(
        id="count",
        task_id="q1",
        tool="count_records",
        argument_intent={
            "scope": [{
                "field_concept": "target_gene",
                "operator": "in",
                "value_from": {
                    "tool_intent_id": "lookup",
                    "output": "canonical_values",
                },
            }],
        },
    )
    compiled = compiler.compile_intents(
        (lookup, collection_count),
        tasks={"q1": task},
        evidence=[],
        intent_evidence_ids={"lookup": "req:e1", "count": "req:e2"},
    )

    assert compiled[1].allowed, compiled[1]
    assert (
        compiled[1].call.params["scope"][0]["value_from_evidence"]["cardinality"]
        == "many"
    )
    assert compiled[1].call.params["scope"][0]["value_match_mode"] == "exact_set"

    candidates = [{"value": f"vATPase-{index}"} for index in range(73)]
    source = EvidenceItem(
        id="req:e1",
        round=1,
        kind="content_evidence",
        evidence_role="binding_evidence",
        status="ok",
        tool="gene_value_search",
        source_params={"field_concept": "target_gene", "query": "vATPase"},
        summary="73 family candidates",
        facts={"candidates": candidates[:20], "canonical_candidates": candidates},
        lineage=EvidenceLineage(task_id="q1", tool_call_id="lookup"),
    )
    materialized = materialize_evidence_values(compiled[1].call, [source])

    assert materialized.params["scope"][0]["value"] == [
        f"vATPase-{index}" for index in range(73)
    ]
    assert len(materialized.validated_params().scope[0].value) == 73


def test_grounding_uses_scope_field_without_answer_field_contamination():
    task = Task(
        id="q1",
        question="What RNAi effect evidence is available for PxJHE?",
        goal="Return effect evidence for PxJHE.",
        requirements=TaskRequirementContract(
            answer_requirements=(
                AnswerRequirement(
                    kind="field_values",
                    field_concepts=(
                        "relative_mrna_level",
                        "phenotypic_result",
                    ),
                    scope=(
                        RequirementScope(
                            field_concept="target_gene",
                            operator="eq",
                            value="PxJHE",
                        ),
                    ),
                ),
            ),
        ),
    )
    result = ToolCallCompiler(catalog()).compile_intent(
        ToolIntent(
            id="lookup",
            task_id="q1",
            tool="gene_value_search",
            argument_intent={"query": "PxJHE"},
        ),
        tasks={"q1": task},
        evidence=[],
        intent_evidence_ids={},
    )

    assert result.allowed, result
    assert result.call.params["field_concept"] == "target_gene"


def test_semantic_replan_replaces_requirements_but_preserves_task_identity():
    first = Task(
        id="q1",
        question="Show example records for Plutella xylostella target genes.",
        goal="Show example records.",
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
    corrected = Task(
        id="q1",
        question="Show example records for Plutella xylostella target genes.",
        goal="Show target-gene examples.",
        requirements=TaskRequirementContract(
            answer_requirements=(
                AnswerRequirement(
                    kind="record_set",
                    field_concepts=("target_gene",),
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
    stable = {"q1": first}

    AssistantWorkflow._merge_tasks(stable, (corrected,))

    assert stable["q1"].id == "q1"
    assert stable["q1"].question == first.question
    assert (
        stable["q1"].requirements.answer_requirements[0].field_concepts
        == ("target_gene",)
    )


def test_planner_rejects_string_value_reference_before_compilation():
    raw = {
        "tasks": [{
            "id": "q1",
            "question": "Show records.",
            "goal": "Show records.",
            "requirements": {
                "answer_requirements": [{
                    "kind": "record_set",
                    "scope": [{
                        "field_concept": "target_pest",
                        "operator": "eq",
                        "value": "Plutella xylostella",
                    }],
                }],
            },
        }],
        "tool_intents": [{
            "id": "rows",
            "task_id": "q1",
            "tool": "rows_by_entity",
            "argument_intent": {
                "scope": [{
                    "field_concept": "target_pest",
                    "operator": "eq",
                    "value_from": "lookup#canonical_value",
                }],
            },
        }],
    }

    try:
        Planner._validate_reference_shapes(
            PlannerOutput.model_validate(raw),
            raw,
        )
    except StageContractError as exc:
        assert str(exc) == "planner_invalid_value_reference"
    else:
        raise AssertionError("string value_from must be rejected at Planner boundary")


def test_explicit_record_field_mention_is_preserved_in_task_contract():
    task = Task(
        id="q1",
        question="Show example records for Plutella xylostella target genes.",
        goal="Show records.",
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
    output = PlannerOutput(tasks=(task,))

    finalized = Planner._finalize_requirement_contracts(
        output,
        {
            "field_mentions": [{
                "surface": "target genes",
                "field_concept": "target_gene",
            }],
        },
    )

    requirement = finalized.tasks[0].requirements.answer_requirements[0]
    assert requirement.field_concepts == ("target_gene",)
