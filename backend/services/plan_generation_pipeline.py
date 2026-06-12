"""Strict v2 plan generation pipeline."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Callable

from pydantic import TypeAdapter, ValidationError

from runtime_env import get_llm_runtime_settings

from .assistant_runtime_guards import AssistantCapacityError, llm_gate
from .contracts import PlanProposal, TrustedSlots, ValidatedPlan, fingerprint
from .deepseek_http_client import post_chat_completions
from .filter_contract import missing_filters, normalize_operator
from .plan_posthoc_guard import PlanPosthocGuard
from .sql_builder import SqlBuilder


DATA_TOOLS = {"data.query_records", "data.aggregate_records", "data.compare_records"}
COMPANION_TOOLS = {"assistant.answer_concept", "assistant.summarize_results", "ui.open_table"}
_PLAN_ADAPTER = TypeAdapter(PlanProposal)


@dataclass
class RequestPlanResult:
    success: bool
    failure_reason: str = ""
    planner_source: str = "llm_tool_plan_v2"
    llm_raw: dict[str, Any] = field(default_factory=dict)
    proposal: PlanProposal | None = None
    validated_subplans: list[ValidatedPlan] = field(default_factory=list)
    contract_errors: list[dict[str, Any]] = field(default_factory=list)
    trace: dict[str, Any] = field(default_factory=dict)

    @property
    def plan_type(self) -> str:
        return self.proposal.plan_type if self.proposal else "single"

    @property
    def shared_scope(self) -> dict[str, Any]:
        return dict(self.proposal.shared_scope) if self.proposal else {}

    @property
    def merge_plan(self) -> dict[str, Any]:
        return dict(self.proposal.merge_plan) if self.proposal else {}

    @property
    def subplans(self) -> list[dict[str, Any]]:
        if not self.proposal:
            return []
        return [item.model_dump(mode="python") for item in self.proposal.subplans]

    @property
    def implemented_subplans(self) -> list[ValidatedPlan]:
        return self.validated_subplans

    @property
    def accepted_plan(self) -> ValidatedPlan | None:
        return self.validated_subplans[0] if self.validated_subplans else None

    @property
    def implemented_plan(self) -> ValidatedPlan | None:
        return self.accepted_plan

    @property
    def guarded_plan(self) -> dict[str, Any]:
        return self.proposal.subplans[0].model_dump(mode="python") if self.proposal else {}

    @property
    def normalized_plan(self) -> dict[str, Any]:
        return self.guarded_plan

    @property
    def llm_raw_plan(self) -> dict[str, Any]:
        return dict(self.llm_raw)


class PlanGenerationPipeline:
    """Validate the LLM proposal once, guard each subplan, and optionally regenerate."""

    def __init__(
        self,
        *,
        llm_adapter: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
        sql_builder: SqlBuilder | None = None,
        posthoc_guard: PlanPosthocGuard | None = None,
    ):
        self.llm_adapter = llm_adapter or self._live_llm_adapter
        self.sql_builder = sql_builder or SqlBuilder()
        self.posthoc_guard = posthoc_guard or PlanPosthocGuard(sql_builder=self.sql_builder)

    def run(self, ctx, hints: dict[str, Any] | None = None) -> RequestPlanResult:
        trusted_slots = self._build_trusted_slots(ctx)
        evidence = self._planner_evidence(ctx, hints or {}, trusted_slots)
        raw_v1 = self.llm_adapter({"query": ctx.query, "evidence": evidence})
        evaluation = self._evaluate(ctx, raw_v1, trusted_slots, second_pass=False)

        raw_v2: dict[str, Any] = {}
        if evaluation["should_regenerate"]:
            raw_v2 = self.llm_adapter(
                {
                    "query": ctx.query,
                    "evidence": evidence,
                    "previous_plan": raw_v1,
                    "contract_errors": evaluation["errors"],
                    "instruction": "Regenerate the complete proposal once. Do not omit or invent semantic fields.",
                }
            )
            evaluation = self._evaluate(ctx, raw_v2, trusted_slots, second_pass=True)

        raw = raw_v2 or raw_v1
        result = RequestPlanResult(
            success=not evaluation["errors"],
            failure_reason=_failure_reason(evaluation["errors"]),
            llm_raw=raw if isinstance(raw, dict) else {},
            proposal=evaluation["proposal"],
            validated_subplans=evaluation["validated_subplans"],
            contract_errors=evaluation["errors"],
            trace={
                "contract_version": "2.0",
                "raw_plan_hash_v1": fingerprint(raw_v1 if isinstance(raw_v1, dict) else {}),
                "raw_plan_hash_v2": fingerprint(raw_v2) if raw_v2 else None,
                "regeneration_attempted": bool(raw_v2),
                "guard_results": evaluation["guard_results"],
                **dict(evaluation.get("normalization") or {}),
            },
        )
        self._apply_to_context(ctx, result)
        return result

    def _evaluate(
        self,
        ctx,
        raw: dict[str, Any],
        trusted_slots: TrustedSlots,
        *,
        second_pass: bool,
    ) -> dict[str, Any]:
        errors: list[dict[str, Any]] = []
        proposal = None
        normalization: dict[str, Any] = {"normalization_applied": False, "normalization_changes": [], "normalization_unresolved": []}
        if not isinstance(raw, dict):
            errors.append({"code": "invalid_planner_output", "path": [], "message": "Planner output must be an object."})
        elif raw.get("error"):
            errors.append({"code": "adapter_error", "path": ["llm"], "message": str(raw["error"])[:300]})
        else:
            candidate, normalization = self._normalize_proposal(raw, ctx, trusted_slots)
            candidate = {**candidate, "contract_version": "2.0", "request_id": ctx.request_id}
            try:
                proposal = _PLAN_ADAPTER.validate_python(candidate)
            except ValidationError as exc:
                errors.extend(_validation_errors(exc))

        validated_subplans: list[ValidatedPlan] = []
        guard_results: list[dict[str, Any]] = []
        if proposal:
            for subplan in proposal.subplans:
                route_error = self._route_error(ctx, subplan.tool)
                if route_error:
                    errors.append({**route_error, "subplan_id": subplan.subplan_id})
                    continue
                guard_result = self.posthoc_guard.validate(
                    subplan,
                    trusted_slots,
                    request_id=ctx.request_id,
                    second_pass=second_pass,
                )
                guard_results.append(
                    {
                        "subplan_id": subplan.subplan_id,
                        "status": guard_result.status,
                        **guard_result.to_regeneration_payload(),
                    }
                )
                if guard_result.status == "accept" and guard_result.accepted_plan:
                    validated_subplans.append(guard_result.accepted_plan)
                else:
                    errors.extend(
                        {**error, "subplan_id": subplan.subplan_id}
                        for error in _guard_errors(guard_result)
                    )

        should_regenerate = (
            not second_pass
            and bool(errors)
            and _raw_uses_data_tool(raw)
            and not any(error["code"] == "adapter_error" for error in errors)
        )
        return {
            "proposal": proposal,
            "validated_subplans": validated_subplans,
            "errors": [] if should_regenerate else errors,
            "should_regenerate": should_regenerate,
            "guard_results": guard_results,
            "normalization": normalization,
        }

    def _normalize_proposal(self, raw: dict[str, Any], ctx, trusted_slots: TrustedSlots) -> tuple[dict[str, Any], dict[str, Any]]:
        candidate = dict(raw)
        normalization = {
            "normalization_applied": False,
            "normalization_changes": [],
            "normalization_unresolved": [],
        }
        subplans = candidate.get("subplans")
        if not isinstance(subplans, list):
            return candidate, normalization

        normalized_subplans = []
        for index, subplan in enumerate(subplans):
            if not isinstance(subplan, dict):
                normalization["normalization_unresolved"].append({"subplan_index": index, "reason": "non_object_subplan"})
                normalized_subplans.append(subplan)
                continue
            normalized, changes, unresolved = self._normalize_subplan(subplan, ctx, trusted_slots)
            if changes:
                normalization["normalization_applied"] = True
                normalization["normalization_changes"].append({"subplan_index": index, "changes": changes})
            if unresolved:
                normalization["normalization_unresolved"].append({"subplan_index": index, "issues": unresolved})
            normalized_subplans.append(normalized)

        candidate["subplans"] = normalized_subplans
        if normalization["normalization_unresolved"]:
            normalization["normalization_applied"] = True
        return candidate, normalization

    def _normalize_subplan(
        self,
        subplan: dict[str, Any],
        ctx,
        trusted_slots: TrustedSlots,
    ) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
        normalized = {
            key: value
            for key, value in subplan.items()
            if key in {"subplan_id", "question", "dependency", "depends_on", "tool", "intent", "input"}
        }
        changes: list[dict[str, Any]] = []
        unresolved: list[dict[str, Any]] = []

        input_obj = dict(subplan.get("input") or {})
        tool = str(normalized.get("tool") or "")
        intent = str(normalized.get("intent") or "")
        question = str(normalized.get("question") or getattr(ctx, "query", "") or "")

        expected_intent = {
            "assistant.answer_concept": "explain",
            "assistant.summarize_results": "explain",
            "assistant.clarify": "clarify",
            "ui.open_table": "navigate",
        }.get(tool)
        if expected_intent and intent != expected_intent:
            normalized["intent"] = expected_intent
            changes.append({"field": "intent", "action": "normalize_for_tool", "from": intent, "to": expected_intent})
            intent = expected_intent

        input_obj, input_changes, input_unresolved = self._normalize_input(input_obj, tool, intent, question, ctx, trusted_slots)
        if input_changes:
            changes.extend(input_changes)
        if input_unresolved:
            unresolved.extend(input_unresolved)
        normalized["input"] = input_obj

        if "depends_on" in normalized and isinstance(normalized["depends_on"], list):
            normalized["depends_on"] = tuple(normalized["depends_on"])
            changes.append({"field": "depends_on", "action": "list_to_tuple"})

        if tool == "data.lookup_schema":
            if not normalized.get("intent"):
                normalized["intent"] = "lookup"
                changes.append({"field": "intent", "action": "default", "value": "lookup"})
            if not input_obj.get("tables"):
                lookup_tables = self._lookup_tables(ctx, trusted_slots, input_obj)
                if lookup_tables:
                    input_obj["tables"] = lookup_tables
                    changes.append({"field": "input.tables", "action": "filled_from_signal", "value": list(lookup_tables)})
                else:
                    unresolved.append({"field": "input.tables", "reason": "missing_schema_scope"})

        if tool in DATA_TOOLS and not input_obj.get("tables"):
            lookup_tables = self._lookup_tables(ctx, trusted_slots, input_obj)
            if lookup_tables:
                input_obj["tables"] = lookup_tables
                changes.append({"field": "input.tables", "action": "filled_from_signal", "value": list(lookup_tables)})
            else:
                unresolved.append({"field": "input.tables", "reason": "missing_table_scope"})

        if tool == "data.query_records" and not input_obj.get("select"):
            inferred_select = self._semantic_input_value(ctx, "select")
            if inferred_select:
                input_obj["select"] = list(inferred_select)
                changes.append({"field": "input.select", "action": "filled_from_semantic_ir", "value": list(inferred_select)})
            else:
                unresolved.append({"field": "input.select", "reason": "missing_projection"})

        if tool == "data.aggregate_records" and not input_obj.get("aggregations"):
            inferred_aggs = self._semantic_input_value(ctx, "aggregations")
            if inferred_aggs:
                input_obj["aggregations"] = list(inferred_aggs)
                changes.append({"field": "input.aggregations", "action": "filled_from_semantic_ir", "value": list(inferred_aggs)})
            elif intent == "count":
                input_obj["aggregations"] = [{"function": "count", "column": "*"}]
                changes.append({"field": "input.aggregations", "action": "derived_from_intent", "value": [{"function": "count", "column": "*"}]})
            else:
                unresolved.append({"field": "input.aggregations", "reason": "missing_aggregation"})
        if tool == "data.aggregate_records" and not input_obj.get("select"):
            inferred_select = self._semantic_input_value(ctx, "select")
            input_obj["select"] = list(inferred_select or ["*"])
            changes.append({"field": "input.select", "action": "filled_from_semantic_ir" if inferred_select else "default_count_projection", "value": list(input_obj["select"])})

        if tool == "data.compare_records" and not input_obj.get("compare_contract"):
            compare_contract = self._semantic_value(ctx, "compare_contract")
            if not compare_contract:
                bound = getattr(ctx, "bound", None)
                compare_contract = getattr(bound, "compare_contract", None)
            if compare_contract:
                input_obj["compare_contract"] = dict(compare_contract)
                changes.append({"field": "input.compare_contract", "action": "filled_from_semantic_ir"})
        if tool == "data.compare_records" and not input_obj.get("select"):
            inferred_select = self._semantic_input_value(ctx, "select")
            input_obj["select"] = list(inferred_select or ["*"])
            changes.append({"field": "input.select", "action": "filled_from_semantic_ir" if inferred_select else "default_compare_projection", "value": list(input_obj["select"])})

        if tool == "assistant.answer_concept":
            if not input_obj.get("text"):
                text = input_obj.pop("concept", None) or input_obj.pop("context", None) or question
                if text:
                    input_obj["text"] = text
                    changes.append({"field": "input.text", "action": "filled_from_legacy_text"})
                else:
                    unresolved.append({"field": "input.text", "reason": "missing_answer_text"})
            input_obj.pop("concept", None)
            input_obj.pop("context", None)

        if tool == "assistant.clarify":
            if not input_obj.get("message"):
                prompt = input_obj.pop("clarification_prompt", None) or question
                if prompt:
                    input_obj["message"] = prompt
                    changes.append({"field": "input.message", "action": "filled_from_legacy_prompt"})
                else:
                    unresolved.append({"field": "input.message", "reason": "missing_clarification_message"})
            input_obj.pop("clarification_prompt", None)

        if tool == "assistant.summarize_results" and not input_obj.get("text"):
            data = input_obj.pop("data", None)
            if data is not None:
                input_obj["text"] = data
                changes.append({"field": "input.text", "action": "filled_from_legacy_data"})
            elif normalized.get("depends_on"):
                source = normalized["depends_on"][0] if isinstance(normalized["depends_on"], (list, tuple)) else str(normalized["depends_on"])
                input_obj["text"] = f"Summarize result from {source}"
                changes.append({"field": "input.text", "action": "filled_from_dependency_reference", "value": source})
            else:
                unresolved.append({"field": "input.text", "reason": "missing_summary_text"})

        normalized["input"] = input_obj
        return normalized, changes, unresolved

    def _normalize_input(
        self,
        input_obj: dict[str, Any],
        tool: str,
        intent: str,
        question: str,
        ctx,
        trusted_slots: TrustedSlots,
    ) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
        normalized = dict(input_obj)
        changes: list[dict[str, Any]] = []
        unresolved: list[dict[str, Any]] = []

        if "table" in normalized:
            legacy_tables = self._as_list(normalized.pop("table"))
            if tool == "ui.open_table" and legacy_tables and not normalized.get("routes"):
                normalized["routes"] = self._routes_from_tables(legacy_tables)
                changes.append({"field": "input.routes", "action": "legacy_table_to_routes"})
            elif legacy_tables and not normalized.get("tables"):
                normalized["tables"] = legacy_tables
                changes.append({"field": "input.tables", "action": "legacy_table_to_tables"})
            elif legacy_tables:
                changes.append({"field": "input.table", "action": "dropped_legacy_field"})

        if tool == "ui.open_table":
            legacy_route_values = []
            for key in ("tables", "table_name"):
                if key in normalized:
                    legacy_route_values.extend(self._as_list(normalized.pop(key)))
                    changes.append({"field": f"input.{key}", "action": "legacy_route_field_removed"})
            if legacy_route_values and not normalized.get("routes"):
                normalized["routes"] = self._routes_from_tables(legacy_route_values)
                changes.append({"field": "input.routes", "action": "legacy_tables_to_routes"})
            for key in ("filters", "select", "group_by", "aggregations", "order_by", "limit"):
                if key in normalized:
                    normalized.pop(key, None)
                    changes.append({"field": f"input.{key}", "action": "dropped_non_navigation_field"})

        if "columns" in normalized:
            legacy_columns = self._as_list(normalized.pop("columns"))
            if legacy_columns and not normalized.get("select"):
                normalized["select"] = legacy_columns
                changes.append({"field": "input.select", "action": "legacy_columns_to_select"})
            elif legacy_columns:
                changes.append({"field": "input.columns", "action": "dropped_legacy_field"})

        if "field" in normalized:
            legacy_field = normalized.pop("field")
            if legacy_field and not normalized.get("column"):
                normalized["column"] = legacy_field
                changes.append({"field": "input.column", "action": "legacy_field_to_column"})
            elif legacy_field:
                changes.append({"field": "input.field", "action": "dropped_legacy_field"})

        filters = normalized.get("filters")
        if isinstance(filters, list):
            new_filters = []
            for item in filters:
                if isinstance(item, dict):
                    item = dict(item)
                    if "field" in item:
                        legacy_field = item.pop("field")
                        if legacy_field and "column" not in item:
                            item["column"] = legacy_field
                            changes.append({"field": "input.filters[].column", "action": "legacy_field_to_column"})
                        elif legacy_field:
                            changes.append({"field": "input.filters[].field", "action": "dropped_legacy_field"})
                    if "property" in item:
                        legacy_property = item.pop("property")
                        if legacy_property and "column" not in item:
                            item["column"] = legacy_property
                            changes.append({"field": "input.filters[].column", "action": "legacy_property_to_column"})
                        elif legacy_property:
                            changes.append({"field": "input.filters[].property", "action": "dropped_legacy_field"})
                    if item.get("column"):
                        original_operator = item.get("operator")
                        normalized_operator = normalize_operator(original_operator)
                        if "operator" not in item:
                            changes.append({"field": "input.filters[].operator", "action": "default", "value": "="})
                        elif original_operator != normalized_operator:
                            changes.append(
                                {
                                    "field": "input.filters[].operator",
                                    "action": "normalize_operator",
                                    "from": original_operator,
                                    "to": normalized_operator,
                                }
                            )
                        item["operator"] = normalized_operator
                    new_filters.append(item)
                else:
                    new_filters.append(item)
            normalized["filters"] = new_filters

        order_by = normalized.get("order_by")
        if isinstance(order_by, list):
            new_order = []
            for item in order_by:
                if isinstance(item, dict):
                    item = dict(item)
                    if "field" in item:
                        legacy_field = item.pop("field")
                        if legacy_field and "column" not in item:
                            item["column"] = legacy_field
                            changes.append({"field": "input.order_by[].column", "action": "legacy_field_to_column"})
                        elif legacy_field:
                            changes.append({"field": "input.order_by[].field", "action": "dropped_legacy_field"})
                    if "direction" in item:
                        direction = str(item.get("direction") or "ASC").upper()
                        canonical = "DESC" if direction.startswith("DESC") else "ASC"
                        if item.get("direction") != canonical:
                            item["direction"] = canonical
                            changes.append({"field": "input.order_by[].direction", "action": "canonicalized", "value": canonical})
                    new_order.append(item)
                else:
                    new_order.append(item)
            normalized["order_by"] = new_order

        aggregations = normalized.get("aggregations")
        if "aggregates" in normalized and not aggregations:
            normalized["aggregations"] = self._as_list(normalized.pop("aggregates"))
            aggregations = normalized.get("aggregations")
            changes.append({"field": "input.aggregations", "action": "legacy_aggregates_to_aggregations"})
        elif "aggregates" in normalized:
            normalized.pop("aggregates", None)
            changes.append({"field": "input.aggregates", "action": "dropped_legacy_field"})
        if "aggregation" in normalized and not aggregations:
            legacy_aggregation = normalized.pop("aggregation")
            normalized["aggregations"] = self._as_list(legacy_aggregation)
            aggregations = normalized.get("aggregations")
            changes.append({"field": "input.aggregations", "action": "legacy_aggregation_to_aggregations"})
        elif "aggregation" in normalized:
            normalized.pop("aggregation", None)
            changes.append({"field": "input.aggregation", "action": "dropped_legacy_field"})
        if isinstance(aggregations, list):
            new_aggs = []
            for item in aggregations:
                if isinstance(item, str):
                    new_aggs.append({"function": item, "column": "*"})
                    changes.append({"field": "input.aggregations[]", "action": "legacy_string_to_aggregation"})
                elif isinstance(item, dict):
                    item = dict(item)
                    if "operation" in item and "function" not in item:
                        item["function"] = item.pop("operation")
                        changes.append({"field": "input.aggregations[].function", "action": "legacy_operation_to_function"})
                    if "type" in item and "function" not in item:
                        item["function"] = item.pop("type")
                        changes.append({"field": "input.aggregations[].function", "action": "legacy_type_to_function"})
                    elif "type" in item:
                        item.pop("type", None)
                        changes.append({"field": "input.aggregations[].type", "action": "dropped_legacy_field"})
                    if "aggregate_type" in item and "function" not in item:
                        item["function"] = item.pop("aggregate_type")
                        changes.append({"field": "input.aggregations[].function", "action": "legacy_aggregate_type_to_function"})
                    elif "aggregate_type" in item:
                        item.pop("aggregate_type", None)
                        changes.append({"field": "input.aggregations[].aggregate_type", "action": "dropped_legacy_field"})
                    if "field" in item:
                        legacy_field = item.pop("field")
                        if legacy_field and "column" not in item:
                            item["column"] = legacy_field
                            changes.append({"field": "input.aggregations[].column", "action": "legacy_field_to_column"})
                        elif legacy_field:
                            changes.append({"field": "input.aggregations[].field", "action": "dropped_legacy_field"})
                    if "distinct_field" in item and "distinct_column" not in item:
                        item["distinct_column"] = item.pop("distinct_field")
                        changes.append({"field": "input.aggregations[].distinct_column", "action": "legacy_distinct_field_to_distinct_column"})
                    new_aggs.append(item)
                else:
                    new_aggs.append(item)
            normalized["aggregations"] = new_aggs

        if tool == "data.lookup_schema" and not normalized.get("task_type"):
            normalized["task_type"] = "lookup"
            changes.append({"field": "input.task_type", "action": "default", "value": "lookup"})
        if tool == "data.lookup_schema" and "description" in normalized:
            normalized.pop("description", None)
            changes.append({"field": "input.description", "action": "dropped_legacy_field"})
        if tool == "ui.open_table" and not normalized.get("task_type"):
            normalized["task_type"] = "navigate"
            changes.append({"field": "input.task_type", "action": "default", "value": "navigate"})
        if tool == "assistant.answer_concept" and not normalized.get("task_type"):
            normalized["task_type"] = "explain"
            changes.append({"field": "input.task_type", "action": "default", "value": "explain"})
        if tool == "assistant.clarify" and not normalized.get("task_type"):
            normalized["task_type"] = "clarify"
            changes.append({"field": "input.task_type", "action": "default", "value": "clarify"})
        if tool == "assistant.summarize_results" and not normalized.get("task_type"):
            normalized["task_type"] = "explain"
            changes.append({"field": "input.task_type", "action": "default", "value": "explain"})

        if tool == "assistant.answer_concept":
            if "concept" in normalized and not normalized.get("text"):
                normalized["text"] = normalized.pop("concept")
                changes.append({"field": "input.text", "action": "legacy_concept_to_text"})
            if "context" in normalized and not normalized.get("text"):
                normalized["text"] = normalized.pop("context")
                changes.append({"field": "input.text", "action": "legacy_context_to_text"})
            normalized.pop("concept", None)
            normalized.pop("context", None)

        if tool == "assistant.clarify":
            if "clarification_prompt" in normalized and not normalized.get("message"):
                normalized["message"] = normalized.pop("clarification_prompt")
                changes.append({"field": "input.message", "action": "legacy_prompt_to_message"})
            if "clarification_needed" in normalized and not normalized.get("message"):
                normalized["message"] = str(normalized.pop("clarification_needed"))
                changes.append({"field": "input.message", "action": "legacy_needed_to_message"})
            normalized.pop("clarification_prompt", None)
            normalized.pop("clarification_needed", None)

        if tool == "assistant.summarize_results" and "data" in normalized and not normalized.get("text"):
            normalized["text"] = normalized.pop("data")
            changes.append({"field": "input.text", "action": "legacy_data_to_text"})
        normalized.pop("data", None)

        if tool == "data.query_records" and not normalized.get("select"):
            inferred = self._semantic_input_value(ctx, "select")
            normalized["select"] = list(inferred or self._default_select(ctx))
            changes.append({"field": "input.select", "action": "filled_from_semantic_ir" if inferred else "default_projection", "value": list(normalized["select"])})

        if tool in DATA_TOOLS and not normalized.get("tables"):
            inferred_tables = self._lookup_tables(ctx, trusted_slots, normalized)
            if inferred_tables:
                normalized["tables"] = inferred_tables
                changes.append({"field": "input.tables", "action": "filled_from_signal", "value": list(inferred_tables)})
        if tool in DATA_TOOLS and not normalized.get("task_type"):
            normalized["task_type"] = intent or "list"
            changes.append({"field": "input.task_type", "action": "default", "value": normalized["task_type"]})

        if tool == "data.aggregate_records" and not normalized.get("aggregations") and intent == "count":
            normalized["aggregations"] = [{"function": "count", "column": "*"}]
            changes.append({"field": "input.aggregations", "action": "derived_from_intent", "value": [{"function": "count", "column": "*"}]})
        if tool == "data.aggregate_records" and not normalized.get("aggregations") and intent in {"rank", "distribution"}:
            normalized["aggregations"] = [{"function": "count", "column": "*"}]
            changes.append({"field": "input.aggregations", "action": "default_count_for_grouped_aggregate", "value": [{"function": "count", "column": "*"}]})
        if tool == "data.aggregate_records" and "aggregate_type" in normalized:
            aggregate_type = normalized.pop("aggregate_type")
            if normalized.get("aggregations"):
                changes.append({"field": "input.aggregate_type", "action": "dropped_legacy_field"})
            else:
                normalized["aggregations"] = [{"function": str(aggregate_type or "count"), "column": "*"}]
                changes.append({"field": "input.aggregations", "action": "legacy_aggregate_type_to_aggregations"})
        if tool == "data.aggregate_records" and not normalized.get("select"):
            inferred = self._semantic_input_value(ctx, "select")
            normalized["select"] = list(inferred or ["*"])
            changes.append({"field": "input.select", "action": "filled_from_semantic_ir" if inferred else "default_count_projection", "value": list(normalized["select"])})
        if tool == "data.compare_records" and not normalized.get("select"):
            inferred = self._semantic_input_value(ctx, "select")
            normalized["select"] = list(inferred or ["*"])
            changes.append({"field": "input.select", "action": "filled_from_semantic_ir" if inferred else "default_compare_projection", "value": list(normalized["select"])})
        if tool == "data.compare_records" and not normalized.get("compare_contract"):
            compare_contract = self._semantic_value(ctx, "compare_contract")
            if not compare_contract:
                bound = getattr(ctx, "bound", None)
                compare_contract = getattr(bound, "compare_contract", None)
            if not compare_contract:
                compare_contract = self._compare_contract_from_legacy_fields(normalized)
            if compare_contract:
                normalized["compare_contract"] = dict(compare_contract)
                changes.append({"field": "input.compare_contract", "action": "filled_from_signal"})
        if tool == "data.compare_records":
            for key in (
                "left_result", "right_result", "left_table", "right_table", "left_result_subplan_id", "right_result_subplan_id",
                "left_source", "right_source", "left", "right", "primary_dataset", "secondary_dataset",
                "compare_on", "comparison_metric", "compare_columns", "comparison_type", "comparisons", "source_subplan_ids", "display", "description",
            ):
                if key in normalized:
                    normalized.pop(key, None)
                    changes.append({"field": f"input.{key}", "action": "dropped_legacy_compare_field"})

        if "limit" in normalized and isinstance(normalized["limit"], str) and normalized["limit"].isdigit():
            normalized["limit"] = int(normalized["limit"])
            changes.append({"field": "input.limit", "action": "string_to_int"})
        if "limit" in normalized:
            try:
                limit_value = int(normalized["limit"])
            except (TypeError, ValueError):
                limit_value = 50
            limit_value = min(500, max(1, limit_value))
            if normalized["limit"] != limit_value:
                normalized["limit"] = limit_value
                changes.append({"field": "input.limit", "action": "clamped", "value": limit_value})

        if tool in DATA_TOOLS:
            trusted_filters = [item.model_dump(mode="python") for item in trusted_slots.filters]
            plan_filters = [dict(item) for item in normalized.get("filters") or [] if isinstance(item, dict)]
            missing = missing_filters(trusted_filters, plan_filters)
            if missing:
                normalized["filters"] = plan_filters + missing
                changes.append({"field": "input.filters", "action": "filled_from_trusted_slots", "count": len(missing)})

        normalized, pruned = self._prune_input_fields(tool, normalized)
        changes.extend(pruned)

        if tool in {"assistant.answer_concept", "assistant.clarify", "assistant.summarize_results"}:
            normalized.pop("table", None)
            normalized.pop("columns", None)
            normalized.pop("field", None)

        return normalized, changes, unresolved

    @staticmethod
    def _as_list(value: Any) -> list[Any]:
        if isinstance(value, (list, tuple)):
            return list(value)
        if value is None:
            return []
        return [value]

    @staticmethod
    def _semantic_input_value(ctx, key: str) -> list[Any]:
        value = PlanGenerationPipeline._semantic_value(ctx, key)
        if isinstance(value, list):
            return value
        if isinstance(value, tuple):
            return list(value)
        return []

    @staticmethod
    def _semantic_value(ctx, key: str) -> Any:
        semantic_ir = getattr(ctx, "semantic_ir", None)
        if semantic_ir is None:
            return None
        if isinstance(semantic_ir, dict):
            return semantic_ir.get(key)
        else:
            return getattr(semantic_ir, key, None)

    @staticmethod
    def _default_select(ctx) -> list[str]:
        bound = getattr(ctx, "bound", None)
        select = list(getattr(bound, "select", None) or [])
        return select or ["Target Pest", "Target Gene", "RNA Type", "Knockdown Efficiency", "Reference"]

    @staticmethod
    def _routes_from_tables(values: list[Any]) -> list[str]:
        routes = []
        for value in values:
            text = str(value or "").strip().lower()
            if text and text not in routes:
                routes.append(text)
        return routes

    @staticmethod
    def _compare_contract_from_legacy_fields(input_obj: dict[str, Any]) -> dict[str, Any]:
        left = input_obj.get("left_table") or input_obj.get("left_result") or input_obj.get("left_result_subplan_id") or input_obj.get("left_source") or input_obj.get("left") or input_obj.get("primary_dataset")
        right = input_obj.get("right_table") or input_obj.get("right_result") or input_obj.get("right_result_subplan_id") or input_obj.get("right_source") or input_obj.get("right") or input_obj.get("secondary_dataset")
        comparisons = input_obj.get("comparisons")
        if (not left or not right) and isinstance(comparisons, list) and len(comparisons) >= 2:
            left = comparisons[0]
            right = comparisons[1]
        source_subplans = input_obj.get("source_subplan_ids")
        if (not left or not right) and isinstance(source_subplans, list) and len(source_subplans) >= 2:
            left = source_subplans[0]
            right = source_subplans[1]
        cohorts = []
        for value in (left, right):
            label = str(value or "").strip()
            if label:
                cohorts.append({"label": label, "value": label, "filters": []})
        if len(cohorts) < 2:
            return {}
        return {"compare_axis": str(input_obj.get("compare_on") or "Source Table"), "cohorts": cohorts, "shared_constraints": []}

    @staticmethod
    def _prune_input_fields(tool: str, input_obj: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        allowed_by_tool = {
            "data.query_records": {"task_type", "tables", "filters", "select", "group_by", "aggregations", "order_by", "limit", "distinct"},
            "data.aggregate_records": {"task_type", "tables", "filters", "select", "group_by", "aggregations", "order_by", "limit", "distinct"},
            "data.compare_records": {"task_type", "tables", "filters", "select", "group_by", "aggregations", "order_by", "limit", "distinct", "compare_contract"},
            "data.lookup_schema": {"task_type", "tables"},
            "assistant.answer_concept": {"task_type", "text"},
            "assistant.clarify": {"task_type", "message", "options"},
            "assistant.summarize_results": {"task_type", "text"},
            "ui.open_table": {"task_type", "routes"},
        }
        allowed = allowed_by_tool.get(tool)
        if not allowed:
            return input_obj, []
        pruned = {}
        changes = []
        for key, value in input_obj.items():
            if key in allowed:
                pruned[key] = value
            else:
                changes.append({"field": f"input.{key}", "action": "dropped_unknown_field"})
        return pruned, changes

    @staticmethod
    def _lookup_tables(ctx, trusted_slots: TrustedSlots, input_obj: dict[str, Any]) -> list[str]:
        tables: list[str] = []
        for source in (
            input_obj.get("tables"),
            getattr(ctx, "route_prior", {}).get("tables"),
            PlanGenerationPipeline._semantic_input_value(ctx, "tables"),
            list(trusted_slots.tables),
        ):
            for item in PlanGenerationPipeline._as_list(source):
                text = str(item).strip()
                if text and text not in tables:
                    tables.append(text)
        return tables

    @staticmethod
    def _route_error(ctx, tool: str) -> dict[str, Any] | None:
        decision = getattr(ctx, "decision", None)
        if bool(getattr(decision, "requires_sql", False)) and tool not in DATA_TOOLS and tool not in COMPANION_TOOLS:
            return {
                "code": "route_prior_tool_mismatch",
                "path": ["tool"],
                "expected": "data tool",
                "actual": tool,
            }
        return None

    @staticmethod
    def _build_trusted_slots(ctx) -> TrustedSlots:
        bound = getattr(ctx, "bound", None)
        raw = bound.to_metadata() if hasattr(bound, "to_metadata") else dict(getattr(ctx, "trusted_constraints", None) or {})
        tables = tuple(raw.get("tables") or raw.get("trusted_tables") or ())
        filters = []
        for item in raw.get("filters") or raw.get("trusted_filters") or ():
            value = dict(item)
            value.setdefault("contract_version", "2.0")
            value.setdefault("request_id", ctx.request_id)
            value.setdefault("source_candidate_id", f"trusted-{fingerprint(value)}")
            filters.append(value)
        entities = []
        for item in raw.get("entities") or raw.get("species") or ():
            value = dict(item)
            value.setdefault("contract_version", "2.0")
            value.setdefault("request_id", ctx.request_id)
            value.setdefault("entity_type", "species")
            value.setdefault("source_candidate_id", f"trusted-{fingerprint(value)}")
            required_filter = value.get("required_filter")
            if not required_filter and value.get("canonical_name"):
                column = "Target Pest" if value.get("entity_type", "species") == "species" else "Target Gene"
                required_filter = {
                    "column": column,
                    "operator": "=",
                    "value": value.get("canonical_name"),
                    "source_candidate_id": value["source_candidate_id"],
                }
                value["required_filter"] = required_filter
            entities.append(value)
        conflicts = tuple(raw.get("conflicts") or ())
        return TrustedSlots(
            contract_version="2.0",
            request_id=ctx.request_id,
            tables=tables,
            filters=tuple(filters),
            entities=tuple(entities),
            conflicts=conflicts,
        )

    @staticmethod
    def _planner_evidence(ctx, hints: dict[str, Any], trusted_slots: TrustedSlots) -> dict[str, Any]:
        return {
            "contract_version": "2.0",
            "request_id": ctx.request_id,
            "route_prior": dict(getattr(ctx, "route_prior", None) or {}),
            "trusted_slots": trusted_slots.model_dump(mode="json"),
            "required_constraints": [item.model_dump(mode="json") for item in trusted_slots.filters],
            "scope_hints": [
                dict(item.scope_hint)
                for item in trusted_slots.entities
                if getattr(item, "scope_hint", None)
            ],
            "consumption_rules": {
                "required_constraints": "Every required constraint must appear in data-tool input.filters with source_candidate_id.",
                "scope_hints": "Scope hints may choose tables only; they never satisfy required filters.",
            },
            "retrieval_hints": {
                "table_hints": list(hints.get("table_hints") or ()),
                "schema_matches": list(hints.get("schema_matches") or ())[:10],
                "value_mappings": list(hints.get("value_mappings") or ())[:10],
                "gene_candidates": list(hints.get("gene_candidates") or ())[:5],
            },
        }

    def _live_llm_adapter(self, payload: dict[str, Any]) -> dict[str, Any]:
        settings = get_llm_runtime_settings()
        if not settings["api_key_present"]:
            return {"error": "api_key_missing"}
        try:
            with llm_gate("planner", timeout_seconds=45):
                response = post_chat_completions(
                    base_url=str(settings["base_url"]),
                    api_key=str(settings["api_key"]),
                    payload={
                        "model": settings["model"],
                        "messages": [
                            {"role": "system", "content": _SYSTEM_PROMPT},
                            {"role": "user", "content": json.dumps(payload, ensure_ascii=False, indent=2)},
                        ],
                        "temperature": 0.0,
                        "max_tokens": 3000,
                        "response_format": {"type": "json_object"},
                    },
                    timeout=45,
                )
            response.raise_for_status()
            data = json.loads(response.json()["choices"][0]["message"]["content"])
            return data if isinstance(data, dict) else {}
        except AssistantCapacityError as exc:
            return {"error": exc.code}
        except Exception as exc:
            return {"error": str(exc)[:300]}

    @staticmethod
    def _apply_to_context(ctx, result: RequestPlanResult) -> None:
        ctx.llm_plan = result.proposal
        ctx.validated_plan = result.accepted_plan if result.success else None
        ctx.validated_plans = list(result.validated_subplans) if result.success else []
        ctx.validation_errors = list(result.contract_errors)
        ctx.sql_compile_status = _last_sql_compile_status(result.trace)
        ctx.plan_generation_trace = {
            "contract_version": "2.0",
            "planner_source": result.planner_source,
            "plan_type": result.plan_type,
            "subplans": result.subplans,
            "validated_subplans": [item.model_dump(mode="json") for item in result.validated_subplans],
            "merge_plan": result.merge_plan,
            "failure_reason": result.failure_reason,
            **result.trace,
        }


def _validation_errors(exc: ValidationError) -> list[dict[str, Any]]:
    return [
        {
            "code": str(item["type"]),
            "path": list(item["loc"]),
            "message": str(item["msg"]),
        }
        for item in exc.errors(include_url=False, include_input=False)
    ]


def _guard_errors(guard_result) -> list[dict[str, Any]]:
    errors = []
    for collection, fallback in (
        (guard_result.hard_missing, "hard_missing"),
        (guard_result.conflicts, "plan_conflict"),
        (guard_result.tool_schema_errors, "tool_schema_error"),
    ):
        for item in collection:
            errors.append(
                {
                    "code": item.get("code") or fallback,
                    "path": [item.get("field") or "plan"],
                    "detail": item,
                }
            )
    return errors


def _raw_uses_data_tool(raw: Any) -> bool:
    if not isinstance(raw, dict):
        return False
    subplans = raw.get("subplans")
    if not isinstance(subplans, list):
        return False
    return any(isinstance(item, dict) and item.get("tool") in DATA_TOOLS for item in subplans)


def _failure_reason(errors: list[dict[str, Any]]) -> str:
    if not errors:
        return ""
    codes = {str(error.get("code") or "") for error in errors}
    messages = " ".join(str(error.get("message") or "") for error in errors)
    if "adapter_error" in codes:
        lowered = messages.lower()
        if "llm_capacity_timeout" in lowered:
            return "llm_capacity_timeout"
        if "api_key_missing" in lowered:
            return "api_key_missing"
        return "adapter_error"
    if "route_prior_tool_mismatch" in codes:
        return "route_prior_tool_mismatch"
    if "sql_compile_failure" in codes:
        return "sql_compile_failure"
    return "contract_error"


def _last_sql_compile_status(trace: dict[str, Any]) -> dict[str, Any]:
    for item in reversed(list(trace.get("guard_results") or ())):
        status = item.get("sql_compile_status")
        if isinstance(status, dict):
            return dict(status)
    return {}


_SYSTEM_PROMPT = """You are the planner for an RNAi database assistant.
Return only one JSON object that exactly follows this v2 shape:
{
  "plan_type": "single|multi",
  "goal": "request goal",
  "shared_scope": {},
  "subplans": [{
    "subplan_id": "p1",
    "question": "sub-task text",
    "dependency": "independent|shared_scope|result_dependent|postprocess_dependent|comparison_dependent|clarification_dependent",
    "depends_on": [],
    "tool": "data.query_records|data.aggregate_records|data.compare_records|data.lookup_schema|assistant.answer_concept|assistant.clarify|assistant.summarize_results|ui.open_table",
    "intent": "list|lookup|count|rank|distribution|compare|explain|navigate|clarify",
    "input": {"task_type": "same intent and all tool-required semantic fields"}
  }],
  "merge_plan": {}
}
Do not emit contract_version or request_id; the server owns them.
Never put tables, filters, select, aggregations, order_by, or limit at plan top level.
Preserve every trusted filter and its source_candidate_id in data-tool input.filters.
Return all subplans together. Do not emit SQL text or unknown fields."""
