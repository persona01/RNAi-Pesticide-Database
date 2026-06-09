"""Strict v2 plan generation pipeline."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Callable

from pydantic import TypeAdapter, ValidationError

from runtime_env import get_llm_runtime_settings

from .contracts import PlanProposal, TrustedSlots, ValidatedPlan, fingerprint
from .deepseek_http_client import post_chat_completions
from .plan_posthoc_guard import PlanPosthocGuard
from .sql_builder import SqlBuilder


DATA_TOOLS = {"data.query_records", "data.aggregate_records", "data.compare_records"}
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
        if not isinstance(raw, dict):
            errors.append({"code": "invalid_planner_output", "path": [], "message": "Planner output must be an object."})
        elif raw.get("error"):
            errors.append({"code": "adapter_error", "path": ["llm"], "message": str(raw["error"])[:300]})
        else:
            candidate = {**raw, "contract_version": "2.0", "request_id": ctx.request_id}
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
        }

    @staticmethod
    def _route_error(ctx, tool: str) -> dict[str, Any] | None:
        decision = getattr(ctx, "decision", None)
        if bool(getattr(decision, "requires_sql", False)) and tool not in DATA_TOOLS:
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
            value.setdefault("source_candidate_id", f"trusted-{fingerprint(value)}")
            filters.append(value)
        entities = []
        for item in raw.get("entities") or ():
            value = dict(item)
            value.setdefault("source_candidate_id", f"trusted-{fingerprint(value)}")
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
    codes = {error.get("code") for error in errors}
    if "adapter_error" in codes:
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
