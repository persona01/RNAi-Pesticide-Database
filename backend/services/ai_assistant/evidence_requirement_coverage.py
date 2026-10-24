from __future__ import annotations

from dataclasses import dataclass
import json
from typing import Any, Literal, Mapping

from .contracts import (
    AnswerRequirement,
    EvidenceItem,
    Task,
    TaskRequirementContract,
    role_supports_answer,
)
from .workbench_tool_contracts import WORKBENCH_TOOLS


RequirementCoverage = Literal["none", "partial", "complete"]
ValidityStatus = Literal["valid", "unverified", "invalid"]


@dataclass(frozen=True)
class RequirementAssessment:
    requirement_index: int
    kind: str
    coverage: RequirementCoverage
    evidence_ids: tuple[str, ...] = ()
    missing_field_concepts: tuple[str, ...] = ()


@dataclass(frozen=True)
class TaskRequirementEvaluation:
    task_id: str
    enough: bool
    coverage: RequirementCoverage
    answer_assessments: tuple[RequirementAssessment, ...]
    accepted_evidence_ids: tuple[str, ...] = ()
    partial_evidence_ids: tuple[str, ...] = ()
    invalid_evidence_ids: tuple[str, ...] = ()
    unresolved_answer_requirement_indexes: tuple[int, ...] = ()


def evaluate_requirements_for_tasks(
    tasks: Mapping[str, Task],
    evidence: list[EvidenceItem],
) -> dict[str, TaskRequirementEvaluation]:
    return {
        task_id: evaluate_task_requirements(
            task.requirements,
            evidence,
            task_id=task_id,
        )
        for task_id, task in tasks.items()
    }


def requirement_evaluation_payload(
    evaluations: Mapping[str, TaskRequirementEvaluation],
) -> list[dict[str, Any]]:
    return [
        {
            "task_id": evaluation.task_id,
            "enough": evaluation.enough,
            "coverage": evaluation.coverage,
            "answer_assessments": [
                {
                    "requirement_index": item.requirement_index,
                    "kind": item.kind,
                    "coverage": item.coverage,
                    "evidence_ids": list(item.evidence_ids),
                    "missing_field_concepts": list(item.missing_field_concepts),
                }
                for item in evaluation.answer_assessments
            ],
            "unresolved_answer_requirements": list(
                evaluation.unresolved_answer_requirement_indexes
            ),
        }
        for evaluation in evaluations.values()
    ]


def evaluate_task_requirements(
    contract: TaskRequirementContract,
    evidence: list[EvidenceItem],
    *,
    task_id: str = "",
    validity_observations: Mapping[str, Mapping[str, ValidityStatus]] | None = None,
) -> TaskRequirementEvaluation:
    """Evaluate explicit task requirements without question-text heuristics."""

    all_task_evidence = tuple(
        item
        for item in evidence
        if not task_id or item.task_id == task_id
    )
    invalid_ids = tuple(dict.fromkeys(
        item.id for item in all_task_evidence if _is_intrinsically_invalid(item)
    ))
    invalid_ids = tuple(dict.fromkeys((
        *invalid_ids,
        *(
            evidence_id
            for evidence_id, observations in (validity_observations or {}).items()
            if "invalid" in observations.values()
        ),
    )))
    usable_evidence = tuple(
        item for item in all_task_evidence if item.id not in set(invalid_ids)
    )
    answer_evidence = tuple(
        item for item in usable_evidence if role_supports_answer(item.evidence_role)
    )
    assessments = tuple(
        _assess_answer_requirement(index, requirement, answer_evidence)
        for index, requirement in enumerate(contract.answer_requirements)
    )
    enough = bool(assessments) and all(
        item.coverage == "complete" for item in assessments
    )
    coverage: RequirementCoverage
    if enough:
        coverage = "complete"
    elif any(item.coverage != "none" for item in assessments):
        coverage = "partial"
    else:
        coverage = "none"
    accepted_ids = tuple(dict.fromkeys(
        evidence_id
        for item in assessments
        if item.coverage == "complete"
        for evidence_id in item.evidence_ids
    ))
    return TaskRequirementEvaluation(
        task_id=task_id,
        enough=enough,
        coverage=coverage,
        answer_assessments=assessments,
        accepted_evidence_ids=accepted_ids,
        partial_evidence_ids=tuple(dict.fromkeys(
            evidence_id
            for item in assessments
            if item.coverage == "partial"
            for evidence_id in item.evidence_ids
        )),
        invalid_evidence_ids=invalid_ids,
        unresolved_answer_requirement_indexes=tuple(
            item.requirement_index
            for item in assessments
            if item.coverage != "complete"
        ),
    )


def _assess_answer_requirement(
    requirement_index: int,
    requirement: AnswerRequirement,
    evidence: tuple[EvidenceItem, ...],
) -> RequirementAssessment:
    evidence = tuple(
        item
        for item in evidence
        if _requirement_scope_matches(requirement, item)
        and _workbench_source_matches(requirement, item)
    )
    matching_ids: tuple[str, ...] = ()
    coverage: RequirementCoverage = "none"
    missing_fields: tuple[str, ...] = ()
    if requirement.kind == "count":
        matching_ids = tuple(
            item.id for item in evidence
            if (item.tool not in WORKBENCH_TOOLS | {"graph_evidence_query"} and _facts_have_count(item.facts))
            or (item.tool == "table_summary" and item.source_params.get("operation") == "count"
                and any(type(r.get("data", {}).get("count")) is int for r in item.facts.get("rows", ())))
        )
        coverage = "complete" if matching_ids else "none"
    elif requirement.kind == "record_set":
        required_fields = tuple(dict.fromkeys(requirement.field_concepts))
        matching_ids = tuple(
            item.id
            for item in evidence
            if _facts_have_record_set_result(item)
            and (
                not required_fields
                or set(required_fields).issubset(_fields_with_values(item))
                or (
                    _valid_empty_query_result(item)
                    and _requirement_fields_match(required_fields, item)
                )
            )
        )
        if matching_ids:
            coverage = (
                "partial"
                if any(
                    item.id in matching_ids and item.status == "page_out_of_range"
                    for item in evidence
                )
                else "complete"
            )
        elif required_fields:
            available_fields = set().union(
                *(_fields_with_values(item) for item in evidence)
            ) if evidence else set()
            missing_fields = tuple(
                field for field in required_fields if field not in available_fields
            )
            if any(_facts_have_record_set_result(item) for item in evidence):
                coverage = "partial"
    elif requirement.kind == "field_values":
        required_fields = tuple(dict.fromkeys(requirement.field_concepts))
        empty_result_ids = tuple(
            item.id
            for item in evidence
            if _valid_empty_query_result(item)
            and _requirement_fields_match(required_fields, item)
        )
        fields_by_evidence = {
            item.id: _fields_with_values(item)
            for item in evidence
        }
        covered_fields = set().union(*fields_by_evidence.values()) if fields_by_evidence else set()
        matching_ids = tuple(
            item.id for item in evidence
            if fields_by_evidence[item.id].intersection(required_fields)
        )
        if empty_result_ids and len(set(requirement.source_sets) & {"selected_materials", "database_public"}) < 2:
            matching_ids = tuple(dict.fromkeys((*matching_ids, *empty_result_ids)))
            missing_fields = ()
            coverage = "complete"
            return RequirementAssessment(
                requirement_index=requirement_index,
                kind=requirement.kind,
                coverage=coverage,
                evidence_ids=matching_ids,
                missing_field_concepts=missing_fields,
            )
        missing_fields = tuple(field for field in required_fields if field not in covered_fields)
        if required_fields and not missing_fields:
            coverage = "complete"
        elif len(missing_fields) < len(required_fields):
            coverage = "partial"
    elif requirement.kind == "distribution":
        matching_ids = tuple(
            item.id
            for item in evidence
            if (_facts_have_list(item.facts, "distribution_items", "tuple_items")
                or (item.tool == "table_summary" and item.source_params.get("operation") == "group_count"
                    and bool(item.facts.get("rows")) and not item.facts.get("has_more")))
            and _requirement_fields_match(requirement.field_concepts, item)
        )
        coverage = "complete" if matching_ids else "none"
    elif requirement.kind == "ranking":
        matching_ids = tuple(
            item.id
            for item in evidence
            if _facts_have_list(item.facts, "ranked_items", "grouped_ranked_items")
            and _requirement_fields_match(requirement.field_concepts, item)
        )
        coverage = "complete" if matching_ids else "none"
    elif requirement.kind == "comparison":
        comparison_ids: set[int] = set()
        matching = []
        for item in evidence:
            comparisons = item.facts.get("comparisons")
            if not isinstance(comparisons, (list, tuple)) or not comparisons:
                continue
            matching.append(item.id)
            for index, comparison in enumerate(comparisons):
                if isinstance(comparison, dict):
                    comparison_ids.add(int(comparison.get("scope_index", index)))
        matching_ids = tuple(matching)
        if len(comparison_ids) >= 2:
            coverage = "complete"
        elif matching_ids:
            coverage = "partial"
        if coverage != "complete" and len(requirement.source_sets) >= 2:
            # A comparison may be executed as one safe distribution per table
            # group. Treat the pair as one requirement instead of forcing a
            # synthetic compare-tool result.
            requested_sources = set(requirement.source_sets)
            source_evidence = {
                str(item.source_params.get("table_group") or ""): item.id
                for item in evidence
                if (
                    _facts_have_list(
                        item.facts,
                        "distribution_items",
                        "ranked_items",
                        "tuple_items",
                    )
                    and _requirement_fields_match(
                        requirement.field_concepts,
                        item,
                    )
                )
            }
            covered_sources = requested_sources.intersection(source_evidence)
            matching_ids = tuple(
                source_evidence[source]
                for source in requirement.source_sets
                if source in source_evidence
            )
            if covered_sources == requested_sources:
                coverage = "complete"
            elif covered_sources:
                coverage = "partial"
    elif requirement.kind == "canonical_mapping":
        matching_ids = tuple(
            item.id
            for item in evidence
            if _canonical_mapping_matches(requirement, item)
            and _facts_have_list(item.facts, "candidates", "matches")
        )
        coverage = "complete" if matching_ids else "none"
    elif requirement.kind == "boundary_response":
        matching_ids = tuple(
            item.id
            for item in evidence
            if bool(item.facts.get("boundary_response"))
        )
        coverage = "complete" if matching_ids else "none"
    workbench_sources = set(requirement.source_sets) & {"selected_materials", "database_public"}
    if coverage == "complete" and workbench_sources:
        covered_sources = set().union(*(
            _item_source_sets(item) for item in evidence if item.id in matching_ids
        )) if matching_ids else set()
        if not workbench_sources.issubset(covered_sources):
            coverage = "partial"
    return RequirementAssessment(
        requirement_index=requirement_index,
        kind=requirement.kind,
        coverage=coverage,
        evidence_ids=matching_ids,
        missing_field_concepts=missing_fields,
    )


def _workbench_source_matches(requirement, item):
    sources = set(requirement.source_sets)
    if item.tool in WORKBENCH_TOOLS:
        return bool(_item_source_sets(item) & sources)
    return "selected_materials" not in sources or "database_public" in sources


def _item_source_sets(item):
    if item.tool not in WORKBENCH_TOOLS:
        return {"database_public"}
    return set(item.facts.get("parameters", {}).get("source_sets") or (
        "database_public" if item.source_params.get("table_group") else "selected_materials",))


def _facts_have_count(facts: dict[str, Any]) -> bool:
    for key in ("total", "count", "total_count"):
        if key in facts and isinstance(facts[key], (int, float)) and not isinstance(facts[key], bool):
            return True
    return False


def _facts_have_list(facts: dict[str, Any], *keys: str) -> bool:
    return any(
        isinstance(facts.get(key), (list, tuple)) and len(facts[key]) > 0
        for key in keys
    )


def _requirement_fields_match(
    required_fields: tuple[str, ...],
    item: EvidenceItem,
) -> bool:
    if not required_fields:
        return True
    declared = {
        str(item.source_params.get("field") or "") if item.tool == "table_summary" else "",
        str(item.source_params.get("group_by") or "") if item.tool == "table_summary" else "",
        str(item.source_params.get("field_concept") or ""),
        *(str(value) for value in item.source_params.get("field_concepts") or ()),
        str(item.source_params.get("group_field_concept") or ""),
        str(item.source_params.get("rank_field_concept") or ""),
        str(item.facts.get("field_concept") or ""),
        *(str(value) for value in item.facts.get("field_concepts") or ()),
        str(item.facts.get("group_field_concept") or ""),
        str(item.facts.get("rank_field_concept") or ""),
    }
    return set(required_fields).issubset(declared - {""})


def _canonical_mapping_matches(
    requirement: AnswerRequirement,
    item: EvidenceItem,
) -> bool:
    if item.tool not in VALUE_SEARCH_TOOLS:
        return False
    required_fields = tuple(dict.fromkeys(requirement.field_concepts))
    if required_fields and not _requirement_fields_match(required_fields, item):
        return False
    expected_tools = {
        "target_gene": "gene_value_search",
        "target_pest": "entity_value_search",
        "reference": "reference_value_search",
    }
    return all(
        item.tool == expected_tools.get(field, "enum_value_search")
        for field in required_fields
    )


def _requirement_scope_matches(
    requirement: AnswerRequirement,
    item: EvidenceItem,
) -> bool:
    if not requirement.scope:
        return True
    source_scopes = [
        *(item.source_params.get("scope") or ()),
        *(
            scope_item
            for scope in item.source_params.get("scopes") or ()
            for scope_item in scope
        ),
    ]
    available = {
        (
            str(scope.get("field_concept") or ""),
            str(scope.get("operator") or "eq"),
            _scope_value_key(scope.get("value")),
        )
        for scope in source_scopes
        if isinstance(scope, dict)
    }
    normalized_fields = {
        str(scope.get("field_concept") or "")
        for scope in source_scopes
        if isinstance(scope, dict)
        and scope.get("value_origin")
        and scope.get("value_from_evidence")
    }
    return all(
        (
            scope.field_concept,
            scope.operator,
            _scope_value_key(scope.value),
        )
        in available
        or scope.field_concept in normalized_fields
        for scope in requirement.scope
    )


def _scope_value_key(value: Any) -> str:
    if isinstance(value, str):
        return " ".join(value.casefold().split())
    return json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)


def _facts_have_record_set_result(item: EvidenceItem) -> bool:
    if has_row_like_values(item):
        return True
    facts = item.facts or {}
    return (
        item.status in {"ok", "empty", "page_out_of_range"}
        and isinstance(facts.get("total_count"), (int, float))
        and not isinstance(facts.get("total_count"), bool)
        and (
            facts["total_count"] == 0
            or item.status == "page_out_of_range"
        )
        and any(isinstance(facts.get(key), (list, tuple)) for key in ROW_KEYS)
    )


def _valid_empty_query_result(item: EvidenceItem) -> bool:
    facts = item.facts or {}
    return (
        item.status == "empty"
        and isinstance(facts.get("total_count"), (int, float))
        and not isinstance(facts.get("total_count"), bool)
        and facts["total_count"] == 0
        and any(isinstance(facts.get(key), (list, tuple)) for key in ROW_KEYS)
    )


def _fields_with_values(item: EvidenceItem) -> set[str]:
    rows: list[dict[str, Any]] = []
    for key in ROW_KEYS:
        value = item.facts.get(key)
        if isinstance(value, (list, tuple)):
            rows.extend(row for row in value if isinstance(row, dict))
    fields = {
        str(field)
        for row in rows
        for field, value in row.items()
        if value not in (None, "")
    }
    if item.tool in WORKBENCH_TOOLS:
        fields = {str(field) for row in rows for field, value in row.get("data", {}).items()
                  if value not in (None, "")}
        if item.tool == "table_summary":
            fields.update(f for f in (item.source_params.get("field"), item.source_params.get("group_by")) if f)
    declared_fields = {
        str(item.source_params.get("field_concept") or ""),
        *(str(value) for value in item.source_params.get("field_concepts") or ()),
        *(str(value) for value in item.source_params.get("effect_fields") or ()),
    }
    return fields.intersection(declared_fields) if declared_fields - {""} else fields


def _is_intrinsically_invalid(item: EvidenceItem) -> bool:
    return (
        item.kind in {"tool_error_evidence", "gate_rejected_evidence"}
        or item.status in {"failed", "rejected"}
        or item.evidence_role == "rejected_evidence"
    )


VALUE_SEARCH_TOOLS = frozenset({
    "entity_value_search",
    "gene_value_search",
    "enum_value_search",
    "reference_value_search",
})

ROW_KEYS = (
    "rows",
    "records",
    "items",
    "matches",
    "effect_records",
    "numeric_items",
    "raw_effect_records",
    "raw_effect_items",
)


def has_row_like_values(item: EvidenceItem) -> bool:
    facts = item.facts or {}
    return any(
        isinstance(facts.get(key), (list, tuple)) and len(facts[key]) > 0
        for key in ROW_KEYS
    )
