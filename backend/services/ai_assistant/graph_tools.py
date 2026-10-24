"""Read-only Assistant adapter for B's bounded published graph query runtime."""
from __future__ import annotations

from .contracts import GraphEvidenceParams, PageRowsFacts


def _immutable(*args, **kwargs):
    raise TypeError("graph evidence facts are immutable")


class FrozenDict(dict):
    __setitem__ = __delitem__ = clear = pop = popitem = setdefault = update = __ior__ = _immutable

    def __deepcopy__(self, memo):
        return self


class FrozenList(list):
    __setitem__ = __delitem__ = append = clear = extend = insert = pop = remove = reverse = sort = __iadd__ = __imul__ = _immutable

    def __deepcopy__(self, memo):
        return self


def freeze_json(value):
    """Keep JSON/list compatibility with V16 projections while blocking mutation."""
    if isinstance(value, dict):
        return FrozenDict({key: freeze_json(item) for key, item in value.items()})
    if isinstance(value, (list, tuple)):
        return FrozenList(freeze_json(item) for item in value)
    return value


def execute_public_graph(connection, params: GraphEvidenceParams, *, call_id: str, task_id: str):
    from services.data_association.graph_query import GraphQueryTool
    from services.data_association.providers import PublishedGraphProvider

    # No caller, Reader submission, workspace or run ownership can enlarge this
    # authority. This adapter never opens Shared Research State.
    provider = PublishedGraphProvider(connection, authorized_submission_ids=(), include_public_records=True)
    return GraphQueryTool(provider).execute(params.query_intent(call_id, f"assistant:{task_id}"))


def expansion_facts(expansion):
    """Preserve expansion provenance and expose ordinary citable row facts."""
    rows = []
    for unit in expansion.evidence_units:
        row = dict(unit.logical_record)
        row.update({
            "evidence_unit_id": unit.evidence_unit_id,
            "subject_ref": unit.subject_ref.model_dump(mode="json"),
            "source_locators": list(unit.source_locators),
            "source_details": [dict(value) for value in unit.source_details],
            "condition_contexts": [dict(value) for value in unit.condition_contexts],
            "outcome_atoms": [atom.model_dump(mode="json") for atom in unit.outcome_atoms],
            "validation_status": unit.validation_status,
            "review_flags": list(unit.review_flags),
            "matched_path_template": unit.matched_path_template,
        })
        rows.append(row)
    page = PageRowsFacts(
        rows=rows, row_count=expansion.returned_count,
        returned_count=expansion.returned_count, total_count=expansion.total_count,
        limit=expansion.limit, offset=expansion.offset, has_more=expansion.has_more,
        is_truncated=expansion.offset > 0 or expansion.has_more,
    )
    return {**page.model_dump(mode="json"), "expansion": expansion.model_dump(mode="json"),
            "count_unit": "evidence_unit", "warnings": list(expansion.warnings)}
