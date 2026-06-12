from __future__ import annotations

import json

from pydantic import ValidationError

from .catalog import TEXT_FIELDS, V16EvidenceCatalog
from .contracts import GateResult, Task, ToolCall, UserConstraints
from .tool_specs import TOOL_SPEC_REGISTRY


DB_TOOLS = frozenset({
    "rows_by_entity", "rows_by_filters", "text_field_search", "count_records",
    "count_by_field_value", "count_non_empty_field", "count_distinct_values", "top_values",
    "value_distribution", "field_pair_counts", "field_presence_summary",
    "compare_count_between_scopes", "compare_distribution_between_scopes", "effect_numeric_extract",
})


class V16Gate:
    def __init__(self, catalog: V16EvidenceCatalog):
        self.catalog = catalog

    def evaluate(
        self,
        call: ToolCall,
        *,
        completed_evidence: set[str],
        current_round_evidence: set[str],
        completed_tasks: set[str],
        tasks: dict[str, Task],
        seen_fingerprints: set[str],
        constraints: UserConstraints,
    ) -> GateResult:
        if call.tool not in self.catalog.gate_view()["tools"]:
            return self.reject(call, "invalid_tool", "tool")
        try:
            params = call.validated_params()
        except ValidationError as exc:
            first = exc.errors()[0]
            path = "params." + ".".join(str(item) for item in first.get("loc", ()))
            if "limit" in path:
                reason = "limit_out_of_range"
            elif "operator" in path:
                reason = "invalid_operator"
            elif call.tool == "count_by_field_value":
                reason = "invalid_tool_shape"
            else:
                reason = "invalid_scope_shape"
            return self.reject(call, reason, path)
        except ValueError:
            return self.reject(call, "invalid_tool", "tool")
        normalized = call.model_copy(update={"params": params.model_dump(mode="json")})
        rendered = json.dumps(normalized.model_dump(mode="json"), ensure_ascii=False)
        executor = self.catalog.executor_view()
        physical = set(executor["table_groups"].keys())
        physical.update(table for tables in executor["table_groups"].values() for table in tables)
        physical.update(
            column for field in executor["fields"].values() for column in field["columns_by_table"].values()
        )
        if any(value and value in rendered for value in physical if value not in self.catalog.table_groups):
            return self.reject(call, "invalid_field_concept", "params")
        group = params.table_group
        if group not in self.catalog.table_groups:
            return self.reject(call, "invalid_table_group", "params.table_group")
        concepts = requested_concepts(params.model_dump(mode="json"))
        for concept in concepts:
            if concept not in self.catalog.fields:
                return self.reject(call, "invalid_field_concept", f"params.{concept}")
        allowed_roles = set(TOOL_SPEC_REGISTRY.allowed_roles(call.tool))
        primary_concepts = requested_primary_concepts(params.model_dump(mode="json"))
        if allowed_roles and any(
            not allowed_roles.intersection(self.catalog.fields[concept].roles)
            for concept in primary_concepts
            if concept in self.catalog.fields
        ):
            return self.reject(call, "invalid_field_role", "params.field_concept")
        if concepts and not any(self.catalog.supports(concept, group) for concept in concepts):
            return self.reject(call, "invalid_field_concept", "params.field_concept")
        if constraints.no_database and call.tool in DB_TOOLS:
            return self.reject(call, "dependency_not_ready", "constraints.no_database")
        if constraints.use_existing_evidence_only:
            return self.reject(call, "dependency_not_ready", "constraints.use_existing_evidence_only")
        task = tasks.get(call.task_id)
        if task and any(dep not in completed_tasks for dep in task.depends_on):
            return self.reject(call, "dependency_not_ready", "task.depends_on")
        fingerprint = call_fingerprint(normalized)
        if fingerprint in seen_fingerprints:
            return self.reject(call, "duplicate_tool_call", "tool_call")
        for index, item in enumerate(params.model_dump(mode="json").get("scope") or []):
            origin = item.get("value_origin")
            value_ref = item.get("value_from_evidence")
            evidence_id = origin or (value_ref or {}).get("evidence_id")
            if evidence_id and evidence_id not in completed_evidence:
                return self.reject(call, "dependency_not_ready", f"params.scope.{index}")
            roles = self.catalog.fields.get(str(item.get("field_concept") or ""))
            if requires_origin(item, roles.roles if roles else (), roles.enums if roles else ()) and not evidence_id:
                return self.reject(call, "missing_value_origin", f"params.scope.{index}.value_origin")
        if call.tool == "count_by_field_value":
            direct = {
                "field_concept": getattr(params, "field_concept", ""),
                "value": getattr(params, "value", None),
            }
            value_ref = getattr(params, "value_from_evidence", None)
            evidence_id = getattr(params, "value_origin", None) or (
                value_ref.evidence_id if value_ref else None
            )
            if evidence_id and evidence_id not in completed_evidence:
                return self.reject(call, "dependency_not_ready", "params.value_origin")
            roles = self.catalog.fields.get(str(direct.get("field_concept") or ""))
            if requires_origin(direct, roles.roles if roles else (), roles.enums if roles else ()) and not evidence_id:
                return self.reject(call, "missing_value_origin", "params.value_origin")
        if call.tool == "text_field_search":
            field = getattr(params, "field_concept", "")
            if field not in TEXT_FIELDS:
                return self.reject(call, "text_search_not_allowed", "params.field_concept")
        if call.tool == "rows_by_entity":
            entity_filters = [
                item
                for item in params.model_dump(mode="json").get("scope") or []
                if "entity" in set(
                    self.catalog.fields.get(str(item.get("field_concept") or "")).roles
                    if self.catalog.fields.get(str(item.get("field_concept") or ""))
                    else ()
                )
            ]
            if not entity_filters:
                return self.reject(call, "invalid_field_role", "params.scope")
        return GateResult(tool_call_id=call.id, allowed=True, normalized_call=normalized)

    @staticmethod
    def reject(call: ToolCall, reason: str, path: str):
        return GateResult(tool_call_id=call.id, allowed=False, reason_code=reason, offending_path=path)


def requested_concepts(params: dict) -> set[str]:
    result = set()
    if params.get("field_concept"):
        result.add(str(params["field_concept"]))
    result.update(str(item) for item in params.get("field_concepts") or ())
    result.update(str(item) for item in params.get("effect_fields") or ())
    for scope in [params.get("scope") or (), *(params.get("scopes") or ())]:
        result.update(str(item["field_concept"]) for item in scope if item.get("field_concept"))
    return result or {"id"}


def requested_primary_concepts(params: dict) -> set[str]:
    result = set()
    if params.get("field_concept"):
        result.add(str(params["field_concept"]))
    result.update(str(item) for item in params.get("field_concepts") or ())
    result.update(str(item) for item in params.get("effect_fields") or ())
    return result


def requires_origin(item: dict, roles: tuple[str, ...] = (), enums: tuple[str, ...] = ()) -> bool:
    field = str(item.get("field_concept") or "")
    value = item.get("value")
    operator = str(item.get("operator") or "eq")
    role_set = set(roles)
    if not role_set.intersection({"entity", "gene", "enum", "reference"}):
        return False
    if isinstance(value, (str, int, float, bool)) and str(value) in set(enums):
        return False
    if isinstance(value, (list, tuple, set, dict)):
        return bool(value)
    text = str(value or "").strip()
    if not text:
        return False
    if operator != "eq":
        return True
    if field == "target_pest" and _latin_binomial(text):
        return False
    return True


def _latin_binomial(value: str) -> bool:
    parts = value.split()
    return (
        len(parts) == 2
        and parts[0][:1].isupper()
        and parts[0][1:].islower()
        and parts[1].islower()
    )


def call_fingerprint(call: ToolCall) -> str:
    return json.dumps(
        {"task_id": call.task_id, "tool": call.tool, "params": call.params},
        ensure_ascii=False, sort_keys=True, default=str,
    )
