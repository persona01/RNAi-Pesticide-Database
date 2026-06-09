"""Prototype: evaluate LLM-led tool planning without touching production flow.

This file is intentionally isolated. It measures plan quality and tool impact;
it does not execute SQL or call get_ai_response.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import statistics
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[3]
BACKEND_DIR = ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from scripts.prototypes.plan_guard import PlanGuard
from scripts.prototypes.plan_vocabulary_normalizer import PlanVocabularyNormalizer
from scripts.prototypes.repair_gate import RepairGate

DEFAULT_CASES_PATH = ROOT / "docs" / "query_test" / "ai_assistant_accuracy_probe_cases_v13.json"
DEFAULT_CASES_PATH_V13_5 = ROOT / "docs" / "query_test" / "ai_assistant_accuracy_probe_cases_v13_5.json"
DEFAULT_CASES_PATH_PLAN_GENERATE_ADVERSARIAL = (
    ROOT / "docs" / "query_test" / "ai_assistant_accuracy_probe_cases_plan_generate_adversarial.json"
)
VALID_TOOLS = {"sql_query", "answer", "open_table", "clarify"}
VALID_GOALS = {"list", "count", "rank", "compare", "distribution", "lookup", "explain", "navigate", "clarify"}
HIGH_VALUE_SHAPES = {"rank", "count", "compare", "distribution"}
VALID_COMPOSE_TOOLS = {
    "compose_list_plan",
    "compose_count_plan",
    "compose_rank_plan",
    "compose_compare_plan",
    "compose_distribution_plan",
    "compose_explain_plan",
    "compose_navigation_plan",
    "compose_clarify_plan",
}

V13_FOCUS60_IDS = [
    "V13-001", "V13-002", "V13-003", "V13-013", "V13-014",
    "V13-020", "V13-021", "V13-023", "V13-027", "V13-028",
    "V13-033", "V13-034", "V13-038", "V13-039", "V13-040",
    "V13-043", "V13-045", "V13-049", "V13-050", "V13-053",
    "V13-054", "V13-056", "V13-057", "V13-064", "V13-069",
    "V13-070", "V13-076", "V13-079", "V13-080", "V13-083",
    "V13-084", "V13-085", "V13-086", "V13-087", "V13-088",
    "V13-089", "V13-090", "V13-091", "V13-092", "V13-096",
    "V13-097", "V13-098", "V13-100", "V13-006", "V13-007",
    "V13-008", "V13-009", "V13-010", "V13-011", "V13-012",
    "V13-017", "V13-018", "V13-068", "V13-071", "V13-072",
    "V13-073", "V13-074", "V13-075", "V13-081", "V13-082",
]


@dataclass(frozen=True)
class ToolImpactConfig:
    name: str
    extract_evidence: bool = False
    bind_trusted_slots: bool = False
    resolve_route_prior: bool = False
    resolve_semantic_ir: bool = False
    resolve_intent: bool = False
    build_reference_plan: bool = False
    validate_plan_contract: bool = False
    repair: bool = False


def _normalize(value: Any) -> str:
    return str(value or "").strip().lower()
def _contains_filter(filters: list[dict[str, Any]], expected: dict[str, Any]) -> bool:
    for actual in filters:
        if not isinstance(actual, dict):
            continue
        if expected.get("column") and actual.get("column") != expected.get("column"):
            continue
        if expected.get("operator") and str(actual.get("operator", "=")).upper() != str(expected.get("operator", "=")).upper():
            continue
        if "value" in expected and str(actual.get("value")).lower() != str(expected.get("value")).lower():
            continue
        return True
    return False


def _score_set(expected: list[Any], actual: list[Any]) -> float:
    expected_set = {json.dumps(item, sort_keys=True, ensure_ascii=False) for item in expected if item not in (None, "")}
    actual_set = {json.dumps(item, sort_keys=True, ensure_ascii=False) for item in actual if item not in (None, "")}
    if not expected_set:
        return 1.0
    return len(expected_set & actual_set) / len(expected_set)


def score_plan(case: dict[str, Any], plan: dict[str, Any], trusted_filters: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Weighted field-level plan score for prototype evaluation."""
    case = PlanVocabularyNormalizer.case(case)
    plan = PlanVocabularyNormalizer.plan(plan)
    trusted_filters = list(trusted_filters or [])
    expected_tool = case.get("expected_tool") or ("answer" if case.get("expected_route") == "concept_answer" else "")
    expected_shape = case.get("expected_shape") or ""
    expected_tables = list(case.get("expected_tables") or [])
    expected_filters = list(case.get("expected_filters") or [])
    if expected_tool == "sql_query" or plan.get("tool") == "sql_query":
        expected_filters = list(trusted_filters or expected_filters)
    expected_select = list(case.get("expected_select") or [])
    expected_group_by = list(case.get("expected_group_by") or [])
    expected_aggs = list(case.get("expected_aggregations") or [])

    parts: dict[str, float] = {}
    parts["tool"] = 1.0 if not expected_tool or plan.get("tool") == expected_tool else 0.0
    parts["task_type"] = 1.0 if not expected_shape or plan.get("task_type") == expected_shape else 0.0
    parts["tables"] = _score_set(expected_tables, list(plan.get("tables") or []))
    actual_filters = list(plan.get("filters") or [])
    parts["filters"] = 1.0 if not expected_filters else sum(
        1 for item in expected_filters if _contains_filter(actual_filters, item)
    ) / len(expected_filters)
    select_score = _score_set(expected_select, list(plan.get("select") or []))
    group_score = _score_set(expected_group_by, list(plan.get("group_by") or []))
    parts["select_group_by"] = (select_score + group_score) / 2

    agg_score = _score_set(expected_aggs, list(plan.get("aggregations") or []))
    order_by = list(plan.get("order_by") or [])
    limit_ok = 1.0 if plan.get("task_type") not in {"rank"} or isinstance(plan.get("limit"), int) else 0.0
    order_ok = 1.0
    if plan.get("task_type") in {"rank", "distribution"} and plan.get("aggregations"):
        aliases = {str(item.get("alias") or "") for item in plan.get("aggregations") or [] if isinstance(item, dict)}
        order_ok = 1.0 if any(item.get("column") in aliases for item in order_by if isinstance(item, dict)) else 0.0
    parts["aggregation_order_limit"] = (agg_score + order_ok + limit_ok) / 3

    compare_contract = (plan.get("metadata") or {}).get("compare_contract") or plan.get("compare_contract") or {}
    if expected_shape == "compare":
        parts["compare_contract"] = 1.0 if compare_contract.get("compare_axis") and len(compare_contract.get("cohorts") or []) >= 2 else 0.0
    else:
        parts["compare_contract"] = 1.0

    weights = {
        "tool": 0.15,
        "task_type": 0.15,
        "tables": 0.10,
        "filters": 0.20,
        "select_group_by": 0.15,
        "aggregation_order_limit": 0.15,
        "compare_contract": 0.10,
    }
    total = round(sum(parts[key] * weights[key] for key in weights), 4)
    return {"total": total, "parts": parts}


class PlanContractValidator:
    """Accept/reject validator. Does not rebuild LLM plans."""

    def validate(self, plan: dict[str, Any], trusted_filters: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
        errors: list[dict[str, Any]] = []
        plan = PlanVocabularyNormalizer.plan(plan)
        trusted_filters = list(trusted_filters or [])
        if not isinstance(plan, dict):
            return [{"code": "plan_not_object", "path": [], "message": "Plan must be an object."}]

        tool = plan.get("tool")
        task_type = plan.get("task_type")
        if tool not in VALID_TOOLS:
            errors.append({"code": "invalid_tool", "path": ["tool"], "actual": tool})
        if task_type not in VALID_GOALS:
            errors.append({"code": "invalid_task_type", "path": ["task_type"], "actual": task_type})

        if tool == "sql_query" and not plan.get("tables"):
            errors.append({"code": "missing_tables", "path": ["tables"]})

        filters = list(plan.get("filters") or [])
        if tool == "sql_query":
            for expected in trusted_filters:
                if not _contains_filter(filters, expected):
                    errors.append({
                        "code": "missing_trusted_filter",
                        "path": ["filters"],
                        "expected": expected,
                    })

        if task_type == "count":
            if not any(item.get("function") == "COUNT" for item in plan.get("aggregations") or [] if isinstance(item, dict)):
                errors.append({"code": "count_missing_count_aggregation", "path": ["aggregations"]})

        if task_type in {"rank", "distribution"}:
            if not plan.get("group_by"):
                errors.append({"code": f"{task_type}_missing_group_by", "path": ["group_by"]})
            if not plan.get("aggregations"):
                errors.append({"code": f"{task_type}_missing_aggregation", "path": ["aggregations"]})
            if not plan.get("order_by"):
                errors.append({"code": f"{task_type}_missing_order_by", "path": ["order_by"]})
            if task_type == "rank" and not isinstance(plan.get("limit"), int):
                errors.append({"code": "rank_missing_limit", "path": ["limit"]})

        if task_type == "compare":
            metadata = plan.get("metadata") or {}
            contract = metadata.get("compare_contract") or plan.get("compare_contract") or {}
            if not contract.get("compare_axis"):
                errors.append({"code": "compare_missing_axis", "path": ["metadata", "compare_contract", "compare_axis"]})
            if len(contract.get("cohorts") or []) < 2:
                errors.append({"code": "compare_missing_cohorts", "path": ["metadata", "compare_contract", "cohorts"]})

        return errors


class EvidencePackBuilder:
    """Build optional evidence for LLM prompt experiments."""

    def build(self, case: dict[str, Any], config: ToolImpactConfig) -> dict[str, Any]:
        query = str(case.get("question") or "")
        evidence: dict[str, Any] = {"query": query}
        hints: dict[str, Any] = {}
        capability = None
        bound = None

        needs_route = config.resolve_route_prior or config.resolve_semantic_ir or config.resolve_intent
        needs_semantic = config.resolve_semantic_ir or config.resolve_intent
        if config.extract_evidence or config.bind_trusted_slots or needs_route or config.build_reference_plan:
            from services.hybrid_retriever import HybridRetriever

            hints = HybridRetriever().extract_hints(query)
            if config.extract_evidence:
                evidence["retrieval_hints"] = _compact_hints(hints)

        if needs_route or config.bind_trusted_slots or config.build_reference_plan:
            from services.capability_router import CapabilityRouter

            capability = CapabilityRouter().decide(query, hints)
            hints["capability_result"] = capability
            if config.resolve_route_prior or config.resolve_intent:
                evidence["route_prior"] = _capability_to_dict(capability)
            if needs_semantic:
                from services.analytic_intent import AnalyticIntentResolver

                semantic_ir = AnalyticIntentResolver().resolve(query, hints)
                evidence["semantic_ir"] = _semantic_ir_to_dict(semantic_ir)
                hints["semantic_ir"] = semantic_ir

        if config.bind_trusted_slots or config.build_reference_plan:
            from services.trusted_slot_binder import TrustedSlotBinder

            bound = TrustedSlotBinder().bind(query, hints, capability)
            hints["bound_slots"] = bound
            evidence["trusted_slots"] = bound.to_metadata() if hasattr(bound, "to_metadata") else {}
            if bool(getattr(capability, "requires_sql", False)):
                evidence["hard_constraints_for_sql_only"] = {
                    "tables_required": True,
                    "filters": _compact_trusted_filters((evidence.get("trusted_slots") or {}).get("filters") or []),
                    "compare_contract": (evidence.get("trusted_slots") or {}).get("compare_contract") or {},
                }

        if config.build_reference_plan:
            from services.plan_skeleton_builder import PlanSkeletonBuilder

            plan = PlanSkeletonBuilder().build(query, hints).to_plan_dict()
            evidence["reference_plan"] = plan

        return evidence


def _compact_hints(hints: dict[str, Any]) -> dict[str, Any]:
    return {
        "table_hints": list(hints.get("table_hints") or []),
        "schema_matches": [
            {key: item.get(key) for key in ("table", "column", "matched_alias", "score") if key in item}
            for item in list(hints.get("schema_matches") or [])[:10]
            if isinstance(item, dict)
        ],
        "value_mappings": list(hints.get("value_mappings") or [])[:10],
        "gene_candidates": list(hints.get("gene_candidates") or [])[:5],
        "entity_hints": hints.get("entity_hints") or {},
    }


def _compact_trusted_filters(filters: list[dict[str, Any]]) -> list[dict[str, Any]]:
    compacted: list[dict[str, Any]] = []
    for item in filters:
        if not isinstance(item, dict):
            continue
        compacted.append(
            {
                "col": item.get("column"),
                "op": item.get("operator"),
                "val": item.get("value"),
            }
        )
    return compacted


def _capability_to_dict(capability: Any) -> dict[str, Any]:
    return {
        "capability": getattr(capability, "capability", ""),
        "confidence": getattr(capability, "confidence", None),
        "reason": getattr(capability, "reason", ""),
        "requires_sql": bool(getattr(capability, "requires_sql", False)),
        "tables": list(getattr(capability, "tables", None) or []),
    }


def _semantic_ir_to_dict(ir: Any) -> dict[str, Any]:
    return {
        "shape": getattr(ir, "shape", ""),
        "tables": list(getattr(ir, "tables", None) or []),
        "constraints": list(getattr(ir, "constraints", None) or []),
        "select": list(getattr(ir, "select", None) or []),
        "group_by": list(getattr(ir, "group_by", None) or []),
        "aggregations": list(getattr(ir, "aggregations", None) or []),
        "order_by": list(getattr(ir, "order_by", None) or []),
        "compare_contract": dict(getattr(ir, "compare_contract", None) or {}),
    }


def _guard_plan(case: dict[str, Any], plan: dict[str, Any]) -> dict[str, Any]:
    return PlanGuard.guard(plan)


class ToolImpactAblationRunner:
    def __init__(
        self,
        *,
        llm_adapter: Callable[[dict[str, Any], ToolImpactConfig, dict[str, Any]], dict[str, Any]],
        repair_adapter: Callable[[dict[str, Any], ToolImpactConfig, dict[str, Any], dict[str, Any], list[dict[str, Any]]], dict[str, Any]] | None = None,
        evidence_builder: EvidencePackBuilder | None = None,
        validator: PlanContractValidator | None = None,
    ):
        self.llm_adapter = llm_adapter
        self.repair_adapter = repair_adapter or llm_adapter
        self.evidence_builder = evidence_builder or EvidencePackBuilder()
        self.validator = validator or PlanContractValidator()

    def run_cases(
        self,
        cases: list[dict[str, Any]],
        configs: list[ToolImpactConfig],
        *,
        repair_mode: str = "off",
        workers: int = 1,
    ) -> dict[str, Any]:
        output_cases: list[dict[str, Any]] = [{} for _ in cases]
        raw_pass_scores: dict[str, list[float]] = {config.name: [] for config in configs}
        first_pass_scores: dict[str, list[float]] = {config.name: [] for config in configs}
        repaired_scores: dict[str, list[float]] = {config.name: [] for config in configs}

        if workers <= 1:
            for index, case in enumerate(cases):
                case_result, first_scores, repaired_scores_case = self._run_case(case, configs, repair_mode)
                output_cases[index] = case_result
                for name, config_result in case_result.items():
                    if name in raw_pass_scores:
                        raw_pass_scores[name].append(((config_result.get("first_pass") or {}).get("raw_score") or {}).get("total") or 0.0)
                for name, score in first_scores.items():
                    first_pass_scores[name].append(score)
                for name, score in repaired_scores_case.items():
                    repaired_scores[name].append(score)
        else:
            with ThreadPoolExecutor(max_workers=workers) as pool:
                futures = {
                    pool.submit(self._run_case, case, configs, repair_mode): index
                    for index, case in enumerate(cases)
                }
                for future in as_completed(futures):
                    index = futures[future]
                    case_result, first_scores, repaired_scores_case = future.result()
                    output_cases[index] = case_result
                    for name, config_result in case_result.items():
                        if name in raw_pass_scores:
                            raw_pass_scores[name].append(((config_result.get("first_pass") or {}).get("raw_score") or {}).get("total") or 0.0)
                    for name, score in first_scores.items():
                        first_pass_scores[name].append(score)
                    for name, score in repaired_scores_case.items():
                        repaired_scores[name].append(score)
        config_names = [config.name for config in configs]
        planner_diagnostics = _aggregate_planner_diagnostics(output_cases, config_names)
        def _mean(values: list[float]) -> float:
            return round(statistics.mean(values), 4) if values else 0.0
        def _std(values: list[float]) -> float:
            return round(statistics.pstdev(values), 4) if len(values) > 1 else 0.0
        return {
            "configs": {
                name: {
                    "raw_plan_score_mean": _mean(raw_pass_scores[name]),
                    "raw_plan_score_std": _std(raw_pass_scores[name]),
                    "normalized_guarded_score_mean": _mean(first_pass_scores[name]),
                    "normalized_guarded_score_std": _std(first_pass_scores[name]),
                    "first_pass_mean": _mean(first_pass_scores[name]),
                    "first_pass_std": _std(first_pass_scores[name]),
                    "repaired_mean": _mean(repaired_scores[name]),
                    "repaired_std": _std(repaired_scores[name]),
                    "repair_delta": round(_mean(repaired_scores[name]) - _mean(first_pass_scores[name]), 4),
                    "case_count": len(first_pass_scores[name]),
                    "repair_attempt_rate": round(
                        sum(
                            1
                            for case in output_cases
                            if (case.get(name) or {}).get("repair", {}).get("attempted")
                        )
                        / max(len(output_cases), 1),
                        4,
                    ),
                    "repair_accept_rate": round(
                        sum(
                            1
                            for case in output_cases
                            if (case.get(name) or {}).get("repair", {}).get("accepted")
                        )
                        / max(
                            sum(
                                1
                                for case in output_cases
                                if (case.get(name) or {}).get("repair", {}).get("attempted")
                            ),
                            1,
                        ),
                        4,
                    ),
                    **planner_diagnostics.get(name, {}),
                }
                for name in first_pass_scores
            },
            "layers": {
                "first_pass": _layer_breakdown(output_cases, config_names, stage="first_pass"),
                "repaired": _layer_breakdown(output_cases, config_names, stage="repaired"),
            },
            "contract_errors": {
                "first_pass": _aggregate_contract_errors(output_cases, config_names, stage="first_pass"),
                "repaired": _aggregate_contract_errors(output_cases, config_names, stage="repaired"),
            },
            "deltas": {
                "first_pass": _config_deltas(first_pass_scores),
                "repaired": _config_deltas(repaired_scores),
            },
            "case_impacts": {
                "first_pass": _case_impacts(output_cases, config_names, stage="first_pass"),
                "repaired": _case_impacts(output_cases, config_names, stage="repaired"),
            },
            "cases": output_cases,
        }

    def _run_case(
        self,
        case: dict[str, Any],
        configs: list[ToolImpactConfig],
        repair_mode: str,
    ) -> tuple[dict[str, Any], dict[str, float], dict[str, float]]:
        case_result = {"id": case.get("id"), "layer": case.get("layer"), "question": case.get("question")}
        first_pass_scores: dict[str, float] = {}
        repaired_scores: dict[str, float] = {}
        for config in configs:
            evidence = self.evidence_builder.build(case, config)
            trusted = list((evidence.get("trusted_slots") or {}).get("filters") or [])
            raw = self.llm_adapter(case, config, evidence)
            extracted_plan = _extract_sql_plan(raw)
            raw_plan = PlanVocabularyNormalizer.plan(extracted_plan)
            guarded_plan = _guard_plan(case, raw_plan)
            first_plan = guarded_plan
            raw_score = score_plan(case, raw_plan, trusted_filters=trusted)
            guarded_score = score_plan(case, guarded_plan, trusted_filters=trusted)
            first_errors = self.validator.validate(first_plan, trusted)
            adapter_error = str(raw.get("error") or "") if isinstance(raw, dict) and raw.get("error") else None
            extractable_plan = bool(extracted_plan)
            first_error_codes = {str(error.get("code") or "") for error in first_errors if isinstance(error, dict)}
            planner_failed = bool(adapter_error) or not extractable_plan or bool(
                first_error_codes & {"invalid_tool", "invalid_task_type"}
            )
            first_score = guarded_score
            first_pass_scores[config.name] = first_score["total"]

            repaired_plan = first_plan
            repaired_raw: dict[str, Any] = {}
            repaired_errors = list(first_errors)
            repaired_score = first_score
            repair_attempted = False
            repair_accepted = False
            repair_details: dict[str, Any] = {}
            if repair_mode != "off":
                repair_errors = list(first_errors)
                if repair_mode == "skeleton-adjudicate":
                    skeleton_plan = _ensure_reference_plan(case, evidence)
                    risk = _plan_conflict_risk(first_plan, skeleton_plan, trusted, first_errors)
                    repair_details["skeleton_candidate"] = _skeleton_candidate(skeleton_plan, risk)
                    repair_details["adjudication_risk"] = risk
                    if skeleton_plan:
                        evidence["reference_plan"] = skeleton_plan
                        evidence["skeleton_candidate"] = repair_details["skeleton_candidate"]
                    should_repair = bool(
                        skeleton_plan
                        and repair_details["skeleton_candidate"].get("status") == "eligible"
                        and risk.get("risk_score", 0.0) >= 0.8
                    )
                    repair_errors = list(first_errors) + [
                        {"code": code, "type": "plan_conflict", "path": ["adjudication"]}
                        for code in risk.get("risk_codes", [])
                    ]
                else:
                    should_repair = repair_mode == "always" or _should_repair(case, first_plan, first_errors, trusted)
                if should_repair:
                    repair_attempted = True
                    repaired_raw = self.repair_adapter(case, config, evidence, first_plan, repair_errors)
                    candidate_plan = _guard_plan(case, _extract_sql_plan(repaired_raw))
                    if candidate_plan:
                        candidate_errors = self.validator.validate(candidate_plan, trusted)
                        candidate_score = score_plan(case, candidate_plan, trusted_filters=trusted)
                        if len(candidate_errors) <= len(first_errors) and candidate_score["total"] >= first_score["total"]:
                            repaired_plan = candidate_plan
                            repaired_errors = candidate_errors
                            repaired_score = candidate_score
                            repair_accepted = True
                            repair_details["selected_source"] = str(
                                repaired_raw.get("selected_source") or repaired_raw.get("decision") or "repair"
                            )

            repaired_scores[config.name] = repaired_score["total"]
            plan_generate_result = {
                "raw_plan": extracted_plan,
                "normalized_plan": raw_plan,
                "guarded_plan": first_plan,
                "evidence": evidence,
                "contract_errors": first_errors,
                "score_trace": {
                    "raw_plan_score": raw_score,
                    "normalized_guarded_score": guarded_score,
                },
                "metadata": {
                    "planner_config": config.name,
                    "repair_mode": repair_mode,
                    "raw_vs_guarded_delta": round(guarded_score["total"] - raw_score["total"], 4),
                    "extractable_plan": extractable_plan,
                    "adapter_error": adapter_error,
                    "planner_failed": planner_failed,
                },
            }
            case_result[config.name] = {
                "plan_generate_result": plan_generate_result,
                "first_pass": {
                    "score": first_score,
                    "raw_score": raw_score,
                    "guarded_score": guarded_score,
                    "plan": first_plan,
                    "llm_raw": _compact_raw(raw),
                    "contract_errors": first_errors,
                },
                "repaired": {
                    "score": repaired_score,
                    "raw_score": score_plan(case, PlanVocabularyNormalizer.plan(_extract_sql_plan(repaired_raw)), trusted_filters=trusted) if repaired_raw else repaired_score,
                    "guarded_score": repaired_score,
                    "plan": repaired_plan,
                    "llm_raw": _compact_raw(repaired_raw) if repaired_raw else {},
                    "contract_errors": repaired_errors,
                },
                "repair": {
                    "mode": repair_mode,
                    "attempted": repair_attempted,
                    "accepted": repair_accepted,
                    "first_error_count": len(first_errors),
                    "repaired_error_count": len(repaired_errors),
                    "score_delta": round(repaired_score["total"] - first_score["total"], 4),
                    **repair_details,
                },
                "llm_raw": _compact_raw(raw),
                "adapter_error": adapter_error,
                "extractable_plan": extractable_plan,
                "raw_plan_empty": not extractable_plan,
                "planner_failed": planner_failed,
                "reference_plan": evidence.get("reference_plan") or {},
            }
        return case_result, first_pass_scores, repaired_scores


def _extract_sql_plan(raw: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(raw, dict):
        return {}
    if isinstance(raw.get("final_plan"), dict):
        return raw["final_plan"]
    if isinstance(raw.get("sql_plan"), dict):
        return raw["sql_plan"]
    if raw.get("tool") in VALID_TOOLS:
        return raw
    return {}


def _ensure_reference_plan(case: dict[str, Any], evidence: dict[str, Any]) -> dict[str, Any]:
    if isinstance(evidence.get("reference_plan"), dict) and evidence["reference_plan"]:
        return evidence["reference_plan"]
    try:
        from services.plan_skeleton_builder import PlanSkeletonBuilder

        query = str(case.get("question") or evidence.get("query") or "")
        plan = PlanSkeletonBuilder().build(query, {}).to_plan_dict()
        evidence["reference_plan"] = plan
        return plan
    except Exception:
        return {}


def _skeleton_candidate(plan: dict[str, Any], risk: dict[str, Any]) -> dict[str, Any]:
    status = "eligible" if _skeleton_eligible(plan) else "ineligible"
    return {
        "source": "skeleton",
        "status": status,
        "confidence": 0.72 if status == "eligible" else 0.0,
        "confidence_reasons": _skeleton_confidence_reasons(plan),
        "plan": plan,
        "locked_fields": list((plan.get("metadata") or {}).get("locked_fields") or []),
        "known_weaknesses": ["select may be broad", "rule may over-detect shape"],
        "risk_score": risk.get("risk_score", 0.0),
        "risk_codes": list(risk.get("risk_codes") or []),
    }


def _skeleton_eligible(plan: dict[str, Any]) -> bool:
    if not isinstance(plan, dict) or not plan:
        return False
    if plan.get("tool") not in {"sql_query", "open_table", "clarify"}:
        return False
    if plan.get("task_type") in {"unknown", "clarify", "explain", "navigate"}:
        return False
    return bool(plan.get("tables") or plan.get("filters") or plan.get("group_by") or plan.get("aggregations"))


def _skeleton_confidence_reasons(plan: dict[str, Any]) -> list[str]:
    reasons = []
    if plan.get("task_type") in HIGH_VALUE_SHAPES:
        reasons.append(f"shape:{plan.get('task_type')}")
    if plan.get("tables"):
        reasons.append("tables_present")
    if plan.get("filters"):
        reasons.append("filters_present")
    if plan.get("group_by") or plan.get("aggregations"):
        reasons.append("aggregation_shape_present")
    return reasons


def _plan_conflict_risk(
    llm_plan: dict[str, Any],
    skeleton_plan: dict[str, Any],
    trusted_filters: list[dict[str, Any]],
    first_errors: list[dict[str, Any]],
) -> dict[str, Any]:
    risk = 0.0
    codes: list[str] = []
    fields: list[str] = []
    if first_errors:
        risk += 1.0
        codes.append("hard_validator_error")

    if not skeleton_plan:
        return {"risk_score": round(risk, 4), "risk_codes": codes, "conflict_fields": fields}

    if llm_plan.get("tool") != skeleton_plan.get("tool"):
        risk += 0.8
        codes.append("tool_conflict")
        fields.append("tool")

    llm_shape = str(llm_plan.get("task_type") or "")
    skeleton_shape = str(skeleton_plan.get("task_type") or "")
    if llm_shape != skeleton_shape and (llm_shape in HIGH_VALUE_SHAPES or skeleton_shape in HIGH_VALUE_SHAPES):
        risk += 0.8
        codes.append("shape_conflict")
        fields.append("task_type")

    if set(llm_plan.get("tables") or []) != set(skeleton_plan.get("tables") or []):
        risk += 0.6
        codes.append("table_conflict")
        fields.append("tables")

    for trusted in trusted_filters:
        if not _contains_filter(list(llm_plan.get("filters") or []), trusted):
            risk += 1.0
            codes.append("trusted_filter_missing")
            fields.append("filters")
            break

    if (
        llm_shape == "list"
        and (skeleton_plan.get("group_by") or skeleton_plan.get("aggregations"))
        and skeleton_shape in HIGH_VALUE_SHAPES
    ):
        risk += 0.8
        codes.append("aggregation_degraded_to_list")
        fields.append("group_by")

    if not codes and set(llm_plan.get("select") or []) != set(skeleton_plan.get("select") or []):
        risk += 0.1
        codes.append("select_only_diff")
        fields.append("select")

    return {
        "risk_score": round(risk, 4),
        "risk_codes": list(dict.fromkeys(codes)),
        "conflict_fields": list(dict.fromkeys(fields)),
    }


def _should_repair(
    case: dict[str, Any],
    plan: dict[str, Any],
    errors: list[dict[str, Any]],
    trusted_filters: list[dict[str, Any]],
) -> bool:
    return RepairGate.should_repair(case, plan, errors, trusted_filters)


def _compact_raw(raw: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(raw, dict):
        return {}
    text = json.dumps(raw, ensure_ascii=False)
    if len(text) <= 2000:
        return raw
    result = {key: raw.get(key) for key in ("goal", "confidence", "error") if key in raw}
    result["truncated"] = True
    result["raw_excerpt"] = text[:2000]
    return result


def _config_deltas(scores: dict[str, list[float]]) -> dict[str, float]:
    names = list(scores)
    if not names:
        return {}
    base = names[0]
    base_mean = sum(scores[base]) / max(len(scores[base]), 1)
    return {
        name: round((sum(values) / max(len(values), 1)) - base_mean, 4)
        for name, values in scores.items()
        if name != base
    }


def _layer_breakdown(
    cases: list[dict[str, Any]],
    config_names: list[str],
    *,
    stage: str,
) -> dict[str, Any]:
    layers: dict[str, dict[str, list[float]]] = {}
    for case in cases:
        layer = str(case.get("layer") or "unknown")
        layers.setdefault(layer, {name: [] for name in config_names})
        for name in config_names:
            stage_payload = (case.get(name) or {}).get(stage) or {}
            score = stage_payload.get("score") or {}
            layers[layer][name].append(float(score.get("total") or 0.0))

    base_name = config_names[0] if config_names else ""
    return {
        layer: {
            name: round(sum(values) / max(len(values), 1), 4)
            for name, values in config_scores.items()
        }
        | (
            {
                "delta_vs_base": {
                    name: round(
                        (sum(values) / max(len(values), 1))
                        - (sum(config_scores.get(base_name, [])) / max(len(config_scores.get(base_name, [])), 1)),
                        4,
                    )
                    for name, values in config_scores.items()
                    if name != base_name
                }
            }
            if base_name
            else {}
        )
        | {"case_count": len(next(iter(config_scores.values()), []))}
        for layer, config_scores in layers.items()
    }


def _aggregate_contract_errors(
    cases: list[dict[str, Any]],
    config_names: list[str],
    *,
    stage: str,
) -> dict[str, Any]:
    summary: dict[str, dict[str, Any]] = {}
    for name in config_names:
        counts: dict[str, int] = {}
        cases_with_errors = 0
        total_errors = 0
        for case in cases:
            stage_payload = (case.get(name) or {}).get(stage) or {}
            errors = list(stage_payload.get("contract_errors") or [])
            if errors:
                cases_with_errors += 1
            total_errors += len(errors)
            for error in errors:
                code = str(error.get("code") or "unknown_error")
                counts[code] = counts.get(code, 0) + 1
        case_count = len(cases)
        summary[name] = {
            "case_error_rate": round(cases_with_errors / max(case_count, 1), 4),
            "error_count_per_case": round(total_errors / max(case_count, 1), 4),
            "error_counts": dict(sorted(counts.items(), key=lambda item: (-item[1], item[0]))),
        }
    return summary


def _aggregate_planner_diagnostics(cases: list[dict[str, Any]], config_names: list[str]) -> dict[str, Any]:
    summary: dict[str, dict[str, Any]] = {}
    for name in config_names:
        adapter_error_cases = 0
        extractable_cases = 0
        planner_failed_cases = 0
        error_counts: dict[str, int] = {}
        for case in cases:
            payload = case.get(name) or {}
            adapter_error = payload.get("adapter_error")
            if adapter_error:
                adapter_error_cases += 1
                code = str(adapter_error)
                error_counts[code] = error_counts.get(code, 0) + 1
            if payload.get("extractable_plan"):
                extractable_cases += 1
            if payload.get("planner_failed"):
                planner_failed_cases += 1
        case_count = len(cases)
        summary[name] = {
            "llm_error_rate": round(adapter_error_cases / max(case_count, 1), 4),
            "planner_extract_success_rate": round(extractable_cases / max(case_count, 1), 4),
            "planner_failure_rate": round(planner_failed_cases / max(case_count, 1), 4),
            "adapter_error_counts": dict(sorted(error_counts.items(), key=lambda item: (-item[1], item[0]))),
        }
    return summary


def _case_impacts(
    cases: list[dict[str, Any]],
    config_names: list[str],
    *,
    stage: str,
) -> dict[str, Any]:
    if not config_names:
        return {}
    base = config_names[0]
    impacts: dict[str, dict[str, list[dict[str, Any]]]] = {}
    for name in config_names[1:]:
        helped: list[dict[str, Any]] = []
        hurt: list[dict[str, Any]] = []
        for case in cases:
            base_score = (((case.get(base) or {}).get(stage) or {}).get("score") or {}).get("total") or 0.0
            score = (((case.get(name) or {}).get(stage) or {}).get("score") or {}).get("total") or 0.0
            delta = round(float(score) - float(base_score), 4)
            if delta == 0:
                continue
            item = {
                "id": case.get("id"),
                "layer": case.get("layer"),
                "delta": delta,
                "question": case.get("question"),
            }
            if delta > 0:
                helped.append(item)
            else:
                hurt.append(item)
        impacts[name] = {
            "helped": sorted(helped, key=lambda item: (-item["delta"], str(item["id"])))[:12],
            "hurt": sorted(hurt, key=lambda item: (item["delta"], str(item["id"])))[:12],
        }
    return impacts


def heuristic_llm_adapter(case: dict[str, Any], _config: ToolImpactConfig, evidence: dict[str, Any]) -> dict[str, Any]:
    """Deterministic fake adapter for no-network smoke and tests."""
    expected_shape = case.get("expected_shape") or "list"
    expected_tool = PlanVocabularyNormalizer.tool(case.get("expected_tool") or ("answer" if case.get("expected_route") == "concept_answer" else "sql_query"))
    trusted_filters = list((evidence.get("trusted_slots") or {}).get("filters") or case.get("expected_filters") or [])
    plan = {
        "tool": expected_tool or "sql_query",
        "task_type": expected_shape or "list",
        "tables": list(case.get("expected_tables") or []),
        "filters": trusted_filters,
        "select": list(case.get("expected_select") or []),
        "group_by": list(case.get("expected_group_by") or []),
        "aggregations": list(case.get("expected_aggregations") or []),
        "order_by": [],
        "limit": 50,
        "metadata": {},
    }
    if plan["task_type"] in {"rank", "distribution"} and plan["aggregations"]:
        alias = plan["aggregations"][0].get("alias") or "count"
        plan["order_by"] = [{"column": alias, "direction": "DESC"}]
    if plan["task_type"] == "rank":
        plan["limit"] = 5
    if plan["task_type"] == "compare":
        contract = (evidence.get("trusted_slots") or {}).get("compare_contract") or (evidence.get("semantic_ir") or {}).get("compare_contract") or {}
        if contract:
            plan["metadata"]["compare_contract"] = contract
    return {"goal": plan["task_type"], "tool_chain": [], "sql_plan": plan, "confidence": 1.0}


def live_llm_adapter(case: dict[str, Any], config: ToolImpactConfig, evidence: dict[str, Any]) -> dict[str, Any]:
    """Call configured LLM and ask for ToolGraphPlan JSON."""
    from runtime_env import get_llm_runtime_settings

    from services.deepseek_http_client import post_chat_completions

    settings = get_llm_runtime_settings()
    if not settings["api_key_present"]:
        return {
            "goal": "",
            "tool_chain": [],
            "sql_plan": {},
            "confidence": 0.0,
            "error": "api_key_missing",
        }

    prompt = _build_live_planner_prompt(case, config, evidence)
    try:
        response = post_chat_completions(
            base_url=str(settings["base_url"]),
            api_key=str(settings["api_key"]),
            payload={
                "model": settings["model"],
                "messages": [
                    {"role": "system", "content": _LIVE_SYSTEM_PROMPT},
                    {"role": "user", "content": prompt},
                ],
                "temperature": 0.0,
                "max_tokens": 2000,
                "response_format": {"type": "json_object"},
            },
            timeout=45,
        )
        response.raise_for_status()
        content = response.json()["choices"][0]["message"]["content"]
        data = json.loads(content)
        return data if isinstance(data, dict) else {}
    except Exception as exc:
        return {
            "goal": "",
            "tool_chain": [],
            "sql_plan": {},
            "confidence": 0.0,
            "error": str(exc)[:300],
        }


def heuristic_repair_adapter(
    case: dict[str, Any],
    _config: ToolImpactConfig,
    evidence: dict[str, Any],
    first_plan: dict[str, Any],
    _validation_errors: list[dict[str, Any]],
) -> dict[str, Any]:
    repaired_plan = dict(first_plan or {})
    if not repaired_plan and evidence.get("reference_plan"):
        repaired_plan = dict(evidence.get("reference_plan") or {})
    return {"goal": repaired_plan.get("task_type", ""), "tool_chain": [], "sql_plan": repaired_plan, "confidence": 1.0}


_LIVE_SYSTEM_PROMPT = """You are an LLM-led planning prototype for an RNAi database assistant.
Return ONLY JSON with this shape:
{
  "goal": "list|count|rank|compare|distribution|lookup|explain|navigate|clarify",
  "tool_chain": [{"tool": "compose_rank_plan", "reason": "short evidence"}],
  "sql_plan": {
    "tool": "sql_query|answer|open_table|clarify",
    "task_type": "list|count|rank|compare|distribution|lookup|explain|navigate|clarify",
    "tables": [],
    "filters": [],
    "select": [],
    "group_by": [],
    "aggregations": [],
    "order_by": [],
    "limit": 50,
    "metadata": {}
  },
  "evidence_bindings": [],
  "confidence": 0.0
}
You are the main planner. Evidence is context, not a forced answer.
Preserve trusted_slots.filters exactly when generating SQL plans.
Use hard_constraints_for_sql_only only when sql_plan.tool is sql_query. If hard_constraints_for_sql_only.tables_required is true, sql plans must include tables.
Ignore those constraints for answer, open_table, and clarify.
If reference_plan is present, use it as a suggestion only; disagree when query evidence supports another plan.
Do not generate SQL text. Generate only the structured plan."""


def _build_live_planner_prompt(case: dict[str, Any], config: ToolImpactConfig, evidence: dict[str, Any]) -> str:
    payload = {
        "case_id": case.get("id"),
        "query": case.get("question"),
        "enabled_tools": {
            "extract_evidence": config.extract_evidence,
            "bind_trusted_slots": config.bind_trusted_slots,
            "resolve_route_prior": config.resolve_route_prior,
            "resolve_semantic_ir": config.resolve_semantic_ir,
            "resolve_intent": config.resolve_intent,
            "build_reference_plan": config.build_reference_plan,
        },
        "available_compose_tools": sorted(VALID_COMPOSE_TOOLS),
        "evidence_pack": evidence,
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


_REPAIR_SYSTEM_PROMPT = """You are repairing an LLM-led SQL plan for an RNAi database assistant.
Return ONLY JSON.
When a skeleton_candidate is present, adjudicate field by field. Do not copy the whole skeleton plan.
Return field_decisions for tool, task_type, tables, filters, group_by, aggregations, and order_by.
Return final_plan with the repaired structured plan.
Preserve user intent, trusted slots, and locked shape fields.
Fix the validator errors and do not widen scope.
Do not generate SQL text."""


def _build_live_repair_prompt(
    case: dict[str, Any],
    config: ToolImpactConfig,
    evidence: dict[str, Any],
    first_plan: dict[str, Any],
    validation_errors: list[dict[str, Any]],
) -> str:
    payload = {
        "case_id": case.get("id"),
        "query": case.get("question"),
        "enabled_tools": {
            "extract_evidence": config.extract_evidence,
            "bind_trusted_slots": config.bind_trusted_slots,
            "resolve_route_prior": config.resolve_route_prior,
            "resolve_semantic_ir": config.resolve_semantic_ir,
            "resolve_intent": config.resolve_intent,
            "build_reference_plan": config.build_reference_plan,
        },
        "available_compose_tools": sorted(VALID_COMPOSE_TOOLS),
        "evidence_pack": evidence,
        "first_pass_plan": first_plan,
        "validator_errors": validation_errors,
        "repair_goal": "fix plan only; field-level adjudication when skeleton candidate exists; do not change user intent",
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def live_repair_llm_adapter(
    case: dict[str, Any],
    config: ToolImpactConfig,
    evidence: dict[str, Any],
    first_plan: dict[str, Any],
    validation_errors: list[dict[str, Any]],
) -> dict[str, Any]:
    from runtime_env import get_llm_runtime_settings

    from services.deepseek_http_client import post_chat_completions

    settings = get_llm_runtime_settings()
    if not settings["api_key_present"]:
        return {
            "goal": "",
            "tool_chain": [],
            "sql_plan": {},
            "confidence": 0.0,
            "error": "api_key_missing",
        }

    prompt = _build_live_repair_prompt(case, config, evidence, first_plan, validation_errors)
    try:
        response = post_chat_completions(
            base_url=str(settings["base_url"]),
            api_key=str(settings["api_key"]),
            payload={
                "model": settings["model"],
                "messages": [
                    {"role": "system", "content": _REPAIR_SYSTEM_PROMPT},
                    {"role": "user", "content": prompt},
                ],
                "temperature": 0.0,
                "max_tokens": 2000,
                "response_format": {"type": "json_object"},
            },
            timeout=45,
        )
        response.raise_for_status()
        content = response.json()["choices"][0]["message"]["content"]
        data = json.loads(content)
        return data if isinstance(data, dict) else {}
    except Exception as exc:
        return {
            "goal": "",
            "tool_chain": [],
            "sql_plan": {},
            "confidence": 0.0,
            "error": str(exc)[:300],
        }


def _load_cases(case_set: str, cases_path: Path) -> list[dict[str, Any]]:
    suite = json.loads(cases_path.read_text(encoding="utf-8"))
    cases = list(suite.get("cases") or [])
    if case_set == "v13_focus60":
        ids = set(V13_FOCUS60_IDS)
        return [case for case in cases if case.get("id") in ids]
    if case_set == "v13_5":
        return cases
    if case_set == "plan_generate_adversarial":
        return cases
    if case_set == "all_v13":
        return cases
    raise ValueError(f"Unknown case set: {case_set}")


def _default_configs() -> list[ToolImpactConfig]:
    configs = [
        ToolImpactConfig(name="llm_only"),
        ToolImpactConfig(name="extract_evidence", extract_evidence=True),
        ToolImpactConfig(name="trusted_slots", extract_evidence=True, bind_trusted_slots=True),
        ToolImpactConfig(name="route_prior_only", extract_evidence=True, resolve_route_prior=True),
        ToolImpactConfig(name="semantic_ir_only", extract_evidence=True, resolve_semantic_ir=True),
        ToolImpactConfig(name="route_prior_plus_slots", extract_evidence=True, bind_trusted_slots=True, resolve_route_prior=True),
        ToolImpactConfig(name="semantic_ir_plus_slots", extract_evidence=True, bind_trusted_slots=True, resolve_semantic_ir=True),
        ToolImpactConfig(name="resolve_intent_full", extract_evidence=True, bind_trusted_slots=True, resolve_route_prior=True, resolve_semantic_ir=True),
        ToolImpactConfig(name="resolve_intent", extract_evidence=True, bind_trusted_slots=True, resolve_intent=True),
        ToolImpactConfig(name="reference_plan", extract_evidence=True, bind_trusted_slots=True, resolve_intent=True, build_reference_plan=True),
        ToolImpactConfig(name="validate_contract", extract_evidence=True, bind_trusted_slots=True, resolve_intent=True, build_reference_plan=True, validate_plan_contract=True),
    ]
    return configs


def _select_configs(names: str | None) -> list[ToolImpactConfig]:
    configs = _default_configs()
    if not names:
        return configs
    wanted = {item.strip() for item in str(names).split(",") if item.strip()}
    selected = [config for config in configs if config.name in wanted]
    if not selected:
        raise ValueError(f"No matching configs for: {names}")
    return selected


def _aggregate_repeat_results(run_results: list[dict[str, Any]]) -> dict[str, Any]:
    if not run_results:
        return {}
    if len(run_results) == 1:
        return run_results[0]

    def _mean(values: list[float]) -> float:
        return round(statistics.mean(values), 4) if values else 0.0

    def _std(values: list[float]) -> float:
        return round(statistics.pstdev(values), 4) if len(values) > 1 else 0.0

    config_names = list((run_results[0].get("configs") or {}).keys())
    aggregated_configs: dict[str, Any] = {}
    for name in config_names:
        metric_buckets: dict[str, list[float]] = {
            "raw_plan_score_mean": [],
            "normalized_guarded_score_mean": [],
            "first_pass_mean": [],
            "repaired_mean": [],
            "repair_delta": [],
            "repair_attempt_rate": [],
            "repair_accept_rate": [],
            "llm_error_rate": [],
            "planner_extract_success_rate": [],
            "planner_failure_rate": [],
        }
        case_count = 0
        for run in run_results:
            config = (run.get("configs") or {}).get(name) or {}
            case_count = int(config.get("case_count") or case_count)
            for metric in metric_buckets:
                if metric in config:
                    metric_buckets[metric].append(float(config.get(metric) or 0.0))
        aggregated_configs[name] = {
            "raw_plan_score_mean": _mean(metric_buckets["raw_plan_score_mean"]),
            "raw_plan_score_std": _std(metric_buckets["raw_plan_score_mean"]),
            "normalized_guarded_score_mean": _mean(metric_buckets["normalized_guarded_score_mean"]),
            "normalized_guarded_score_std": _std(metric_buckets["normalized_guarded_score_mean"]),
            "first_pass_mean": _mean(metric_buckets["first_pass_mean"]),
            "first_pass_std": _std(metric_buckets["first_pass_mean"]),
            "repaired_mean": _mean(metric_buckets["repaired_mean"]),
            "repaired_std": _std(metric_buckets["repaired_mean"]),
            "repair_delta": _mean(metric_buckets["repair_delta"]),
            "repair_delta_std": _std(metric_buckets["repair_delta"]),
            "case_count": case_count,
            "repair_attempt_rate": _mean(metric_buckets["repair_attempt_rate"]),
            "repair_attempt_rate_std": _std(metric_buckets["repair_attempt_rate"]),
            "repair_accept_rate": _mean(metric_buckets["repair_accept_rate"]),
            "repair_accept_rate_std": _std(metric_buckets["repair_accept_rate"]),
            "llm_error_rate": _mean(metric_buckets["llm_error_rate"]),
            "planner_extract_success_rate": _mean(metric_buckets["planner_extract_success_rate"]),
            "planner_failure_rate": _mean(metric_buckets["planner_failure_rate"]),
        }

    return {
        "repeat_count": len(run_results),
        "generated_at": run_results[-1].get("generated_at"),
        "case_set": run_results[-1].get("case_set"),
        "case_count": run_results[-1].get("case_count"),
        "adapter": run_results[-1].get("adapter"),
        "repair_mode": run_results[-1].get("repair_mode"),
        "workers": run_results[-1].get("workers"),
        "configs_requested": run_results[-1].get("configs_requested"),
        "configs": aggregated_configs,
        "run_summaries": [
            {
                "generated_at": run.get("generated_at"),
                "elapsed_seconds": run.get("elapsed_seconds"),
                "configs": {
                    name: {
                        "raw_plan_score_mean": (run.get("configs") or {}).get(name, {}).get("raw_plan_score_mean"),
                        "normalized_guarded_score_mean": (run.get("configs") or {}).get(name, {}).get("normalized_guarded_score_mean"),
                        "first_pass_mean": (run.get("configs") or {}).get(name, {}).get("first_pass_mean"),
                        "repaired_mean": (run.get("configs") or {}).get(name, {}).get("repaired_mean"),
                    }
                    for name in config_names
                },
            }
            for run in run_results
        ],
    }


def _write_report(result: dict[str, Any], out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    md_path = out_path.with_suffix(".md")
    lines = [
        "# LLM Tool Planner Eval",
        "",
        f"- generated_at: {result.get('generated_at')}",
        f"- case_count: {result.get('case_count')}",
        "",
        "## Config Scores",
    ]
    for name, stats in result.get("configs", {}).items():
        lines.append(
            f"- {name}: raw={stats.get('raw_plan_score_mean')}+/-{stats.get('raw_plan_score_std')} "
            f"guarded={stats.get('normalized_guarded_score_mean')}+/-{stats.get('normalized_guarded_score_std')} "
            f"first_pass={stats.get('first_pass_mean')} repaired={stats.get('repaired_mean')} "
            f"delta={stats.get('repair_delta')} attempts={stats.get('repair_attempt_rate')} accepts={stats.get('repair_accept_rate')}"
        )
    if result.get("deltas"):
        lines.append("")
        lines.append("## Deltas")
        for stage_name, delta_map in result["deltas"].items():
            lines.append(f"- {stage_name}")
            for name, delta in delta_map.items():
                lines.append(f"  - {name}: {delta:+.4f}")
    if result.get("contract_errors"):
        lines.append("")
        lines.append("## Contract Errors")
        for stage_name, stage_summary in result["contract_errors"].items():
            lines.append(f"- {stage_name}")
            for name, stats in stage_summary.items():
                lines.append(
                    f"  - {name}: case_error_rate={stats.get('case_error_rate')}, error_count_per_case={stats.get('error_count_per_case')}"
                )
                error_counts = stats.get("error_counts") or {}
                for code, count in list(error_counts.items())[:8]:
                    lines.append(f"    - {code}: {count}")
    if result.get("layers"):
        lines.append("")
        lines.append("## Layer Breakdown")
        for stage_name, stage_layers in result["layers"].items():
            lines.append(f"- {stage_name}")
            for layer, metrics in stage_layers.items():
                lines.append(f"  - {layer}")
                for name, value in metrics.items():
                    if name in {"case_count", "delta_vs_base"}:
                        continue
                    lines.append(f"    - {name}: {value}")
                delta_map = metrics.get("delta_vs_base") or {}
                for name, value in delta_map.items():
                    lines.append(f"    - delta_vs_base[{name}]: {value:+.4f}")
    if result.get("case_impacts"):
        lines.append("")
        lines.append("## Case Impacts")
        for stage_name, stage_impacts in result["case_impacts"].items():
            lines.append(f"- {stage_name}")
            for name, payload in stage_impacts.items():
                helped = payload.get("helped") or []
                hurt = payload.get("hurt") or []
                lines.append(f"  - {name}: helped={len(helped)} hurt={len(hurt)}")
                for item in helped[:5]:
                    lines.append(f"    - helped {item.get('id')} {item.get('layer')}: {item.get('delta'):+.4f}")
                for item in hurt[:5]:
                    lines.append(f"    - hurt {item.get('id')} {item.get('layer')}: {item.get('delta'):+.4f}")
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Prototype LLM-led planner tool impact evaluation")
    parser.add_argument("--case-set", default="v13_focus60", choices=["v13_focus60", "all_v13", "v13_5", "plan_generate_adversarial"])
    parser.add_argument("--cases", type=Path, default=None)
    parser.add_argument("--mode", default="ablation", choices=["ablation"])
    parser.add_argument("--adapter", default="heuristic", choices=["heuristic", "live"])
    parser.add_argument("--configs", default="llm_only,semantic_ir_plus_slots,resolve_intent_full")
    parser.add_argument("--limit", type=int, default=10, help="Optional first N selected cases for smoke runs")
    parser.add_argument("--workers", type=int, default=16)
    parser.add_argument("--repair-mode", default="off", choices=["off", "errors", "always", "skeleton-adjudicate"])
    parser.add_argument("--repeat", type=int, default=1, help="Number of repeated runs for stability evaluation")
    parser.add_argument("--no-write", action="store_true")
    parser.add_argument("--out", type=Path, default=None)
    ns = parser.parse_args(argv)

    if ns.cases:
        cases_path = ns.cases
    elif ns.case_set == "v13_5":
        cases_path = DEFAULT_CASES_PATH_V13_5
    elif ns.case_set == "plan_generate_adversarial":
        cases_path = DEFAULT_CASES_PATH_PLAN_GENERATE_ADVERSARIAL
    else:
        cases_path = DEFAULT_CASES_PATH
    cases = _load_cases(ns.case_set, cases_path)
    if ns.limit:
        cases = cases[: ns.limit]
    configs = _select_configs(ns.configs)
    adapter = live_llm_adapter if ns.adapter == "live" else heuristic_llm_adapter
    runner = ToolImpactAblationRunner(llm_adapter=adapter, repair_adapter=live_repair_llm_adapter if ns.adapter == "live" else heuristic_repair_adapter)
    run_results: list[dict[str, Any]] = []
    repeat = max(int(ns.repeat or 1), 1)
    for _ in range(repeat):
        start = time.perf_counter()
        result = runner.run_cases(cases, configs, repair_mode=ns.repair_mode, workers=ns.workers)
        result.update({
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "case_set": ns.case_set,
            "case_count": len(cases),
            "elapsed_seconds": round(time.perf_counter() - start, 2),
            "adapter": "heuristic_no_network",
            "repair_mode": ns.repair_mode,
            "workers": ns.workers,
            "configs_requested": ns.configs,
        })
        result["adapter"] = ns.adapter
        run_results.append(result)

    result = _aggregate_repeat_results(run_results)
    if ns.no_write:
        if repeat > 1:
            print(json.dumps({"repeat_count": repeat, "configs": result.get("configs", {}), "run_summaries": result.get("run_summaries", []), "case_count": result.get("case_count")}, indent=2, ensure_ascii=False))
        else:
            single = run_results[0]
            print(json.dumps({"configs": single["configs"], "deltas": single["deltas"], "contract_errors": single["contract_errors"], "layers": single["layers"], "case_impacts": single["case_impacts"], "case_count": len(cases)}, indent=2, ensure_ascii=False))
    else:
        out = ns.out or Path(tempfile.gettempdir()) / f"llm_planner_eval_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        _write_report(result, out)
        print(f"Saved {out}")
        print(f"Saved {out.with_suffix('.md')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
