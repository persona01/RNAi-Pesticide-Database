"""AI assistant accuracy probe v13.

Runs architecture-layered accuracy cases with four workers by default.
The runner scores both the final answer and the earliest observable layer
where the response diverged from the case contract.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import requests
from sse_client import stream_ai_chat


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CASES_PATH = ROOT / "docs" / "query_test" / "ai_assistant_accuracy_probe_cases_v13.json"
DEFAULT_OUT_PATH = ROOT / "docs" / "query_test" / "probe_results_v13.json"
DEFAULT_BASE_URL = "http://127.0.0.1:5000"
DEFAULT_WORKERS = 4
DEFAULT_TIMEOUT = 90
DEFAULT_ACTOR_PREFIX = "probe-v13"
VALID_TABLES = {"higs", "migs", "others", "sigs", "vigs"}
SQL_FAMILY_MODES = {"sql_result", "multi_sql_result"}
NON_SQL_EXPECTED_MODES = {"concept_answer", "product_help", "ui_route", "clarify"}
SCORED_FIELDS = (
    "route_pass",
    "index_pass",
    "slot_pass",
    "shape_pass",
    "plan_pass",
    "sql_pass",
    "response_pass",
)
REQUIRED_CASE_FIELDS = {
    "id",
    "group",
    "layer",
    "question",
    "expected_route",
    "expected_tool",
    "expected_answer_mode",
    "expected_shape",
    "expected_tables",
    "expected_filters",
    "expected_select",
    "expected_group_by",
    "expected_aggregations",
    "expected_trace",
    "negative_assertions",
    "fault_targets",
}

TABLE_COLUMNS = {
    "higs": {"row_id", "ID", "Transgenic Plant", "Plant Taxonomy ID", "Transgenic Site", "Transgenic  Site", "Transformation Method", "Expression System", "Vector", "Target Pest", "Pest Taxonomy ID", "Pest Order", "Pest Developmental Stage", "RNA Type", "RNA Length", "GC Content", "RNA Pesticide sequence", "mRNA Sequence", "MFE Secondary Structure", "Centroid Secondary Structure", "Target Gene", "Accession", "Gene Type", "Gene Function", "Experimental Environment", "Duration", "Knockdown Efficiency", "Relative mRNA Level", "Phenotype", "RNAi Efficiency on Phenotype", "Phenotypic Result", "Notes", "Reference", "DOI"},
    "migs": {"row_id", "ID", "Microbe", "Microbe Taxonomy ID", "Microbe Category", "Vector", "Yield", "Target Pest", "Pest Taxonomy ID", "Pest Order", "Pest Developmental Stage", "RNA Type", "RNA Length", "GC Content", "RNA Pesticide sequence", "mRNA Sequence", "MFE Secondary Structure", "Centroid Secondary Structure", "Target Gene", "Accession", "Gene Type", "Gene Function", "Experimental Environment", "Application Method", "Feeding Material", "Dosage", "Duration", "Knockdown Efficiency", "Relative mRNA Level", "Phenotype", "RNAi Efficiency on Phenotype", "Phenotypic Result", "Notes", "Reference", "DOI"},
    "others": {"row_id", "ID", "Target Pest", "Pest Taxonomy ID", "Pest Order", "Pest Developmental Stage", "RNA Type", "RNA Production Method", "RNA Length", "GC Content", "mRNA Sequence", "MFE Secondary Structure", "Centroid Secondary Structure", "Target Gene", "Accession", "Gene Type", "Gene Function", "Experimental Environment", "Application Method", "Delivery Material", "Feeding Material", "Dosage", "Duration", "Knockdown Efficiency", "Relative mRNA Level", "Phenotype", "RNAi Efficiency on Phenotype", "Phenotypic Result", "Notes", "Reference", "DOI", "RNA Pesticide sequence"},
    "sigs": {"row_id", "ID", "Target Pest", "Pest Taxonomy ID", "Pest Order", "Pest Developmental Stage", "RNA Type", "RNA Production Method", "RNA Length", "GC Content", "RNA Pesticide sequence", "mRNA Sequence", "MFE Secondary Structure", "Centroid Secondary Structure", "Target Gene", "Accession", "Gene Type", "Gene Function", "Experimental Environment", "Delivery Material", "Feeding Material", "Dosage", "Duration", "Knockdown Efficiency", "Relative mRNA Level", "Phenotype", "RNAi Efficiency on Phenotype", "Phenotypic Result", "Notes", "Reference", "DOI"},
    "vigs": {"row_id", "ID", "Virus", "Virus Taxonomy ID", "Vector", "Target Pest", "Pest Taxonomy ID", "Pest Order", "Pest Developmental Stage", "RNA Type", "RNA Length", "GC Content", "RNA Pesticide sequence", "Target mRNA Sequence", "MFE Secondary Structure", "Centroid Secondary Structure", "Target Gene", "GenBank/Accession", "Gene Type", "Gene Function", "Experimental Environment", "Application Method", "Feeding Material", "Duration", "Knockdown Efficiency", "Relative mRNA Level", "Phenotype", "RNAi Efficiency on Phenotype", "Phenotypic Result", "Notes", "Reference", "DOI"},
}


def load_suite(path: Path) -> dict[str, Any]:
    suite = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(suite.get("cases"), list):
        raise ValueError("suite must contain a cases list")
    return suite


def validate_suite(suite: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    cases = suite.get("cases") or []
    if len(cases) != 100:
        errors.append(f"expected 100 cases, got {len(cases)}")
    ids = []
    for idx, case in enumerate(cases, start=1):
        case_id = str(case.get("id") or "")
        ids.append(case_id)
        missing = sorted(REQUIRED_CASE_FIELDS - set(case))
        if missing:
            errors.append(f"{case_id or idx}: missing fields {missing}")
        expected_id = f"V13-{idx:03d}"
        if case_id != expected_id:
            errors.append(f"{case_id or idx}: expected sequential id {expected_id}")
        if not isinstance(case.get("fault_targets"), list) or not case.get("fault_targets"):
            errors.append(f"{case_id}: fault_targets must be a non-empty list")
        if not isinstance(case.get("negative_assertions"), list):
            errors.append(f"{case_id}: negative_assertions must be a list")
    if len(set(ids)) != len(ids):
        errors.append("case ids must be unique")
    return errors


def _split_csv(value: str | None) -> set[str]:
    if not value:
        return set()
    return {item.strip() for item in str(value).split(",") if item.strip()}


def _filter_cases(cases: list[dict[str, Any]], ns: argparse.Namespace) -> list[dict[str, Any]]:
    ids = _split_csv(ns.case_id)
    layers = _split_csv(ns.layer)
    fault_targets = _split_csv(ns.fault_target)
    filtered = []
    for case in cases:
        if ids and str(case.get("id")) not in ids:
            continue
        if layers and str(case.get("layer")) not in layers:
            continue
        if fault_targets and not (fault_targets & {str(item) for item in case.get("fault_targets") or []}):
            continue
        filtered.append(case)
    return filtered


def _default_smoke_out_path() -> Path:
    stamp = datetime.now(timezone(timedelta(hours=8))).strftime("%Y%m%d_%H%M%S")
    return Path(tempfile.gettempdir()) / f"probe_results_v13_smoke_{stamp}.json"


def _case_messages(case: dict[str, Any]) -> list[dict[str, str]]:
    messages = case.get("messages")
    if isinstance(messages, list) and messages:
        return messages
    return [{"role": "user", "content": str(case.get("question") or "")}]


def _post_case(
    case: dict[str, Any],
    base_url: str,
    timeout: int,
    actor_prefix: str,
    *,
    plan_only: bool = False,
) -> dict[str, Any]:
    case_id = case["id"]
    session_id = f"probe-v13-{case_id}"
    actor_key = f"{actor_prefix}-{case_id}" if actor_prefix else ""
    headers = {"X-Forwarded-For": actor_key} if actor_key else None
    messages = _case_messages(case)
    start = time.perf_counter()
    try:
        body = stream_ai_chat(
            messages, session_id=session_id, plan_only=plan_only,
            base_url=base_url, timeout=timeout, headers=headers,
        )
        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
        return {
            "http_status": 200,
            "elapsed_ms": elapsed_ms,
            "body": body if isinstance(body, dict) else {},
            "environment_error": None,
            "exception": None,
        }
    except requests.HTTPError as exc:
        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
        status = exc.response.status_code if exc.response is not None else 0
        return {"http_status": status, "elapsed_ms": elapsed_ms, "body": {}, "environment_error": "rate_limited" if status == 429 else "http_error", "exception": str(exc)[:200]}
    except requests.Timeout as exc:
        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
        return {"http_status": 0, "elapsed_ms": elapsed_ms, "body": {}, "environment_error": "timeout", "exception": str(exc)[:200]}
    except Exception as exc:
        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
        return {"http_status": 0, "elapsed_ms": elapsed_ms, "body": {}, "environment_error": "exception", "exception": str(exc)[:200]}


def _plan_generation_result(case: dict[str, Any], raw: dict[str, Any]) -> dict[str, Any]:
    body = raw.get("body") or {}
    metadata = body.get("metadata") or {}
    plan_generation = metadata.get("plan_generation") or {}
    planner_source = str(plan_generation.get("planner_source") or "").strip() or None
    failure_reason = str(plan_generation.get("failure_reason") or "").strip() or None
    subplans = list(plan_generation.get("subplans") or [])
    actual_mode = _normalize_answer_mode(metadata.get("answer_mode") or body.get("mode"))
    applicable = bool(plan_generation)
    return {
        "id": case["id"],
        "group": case.get("group"),
        "layer": case.get("layer"),
        "question": case.get("question"),
        "fault_targets": case.get("fault_targets") or [],
        "http_status": raw.get("http_status"),
        "elapsed_ms": raw.get("elapsed_ms"),
        "environment_error": raw.get("environment_error"),
        "exception": raw.get("exception"),
        "actual_mode": actual_mode,
        "plan_generation_applicable": applicable,
        "planner_source": planner_source,
        "planner_failure_reason": failure_reason,
        "plan_type": plan_generation.get("plan_type"),
        "subplan_count": len(subplans),
        "executor_source": plan_generation.get("executor_source"),
        "plan_generation": plan_generation,
        "route": metadata.get("capability"),
        "last_stage": ((metadata.get("pipeline_trace") or {}).get("last_stage")),
        "raw_answer_mode": metadata.get("answer_mode"),
    }


def _dry_case(case: dict[str, Any]) -> dict[str, Any]:
    expected_tool = case.get("expected_tool") or ""
    expected_mode = case.get("expected_answer_mode") or "dry_run"
    expected_route = case.get("expected_route") or ""
    tables = case.get("expected_tables") or []
    sql_query = ""
    if expected_tool == "sql_query":
        table = tables[0] if tables else "sigs"
        sql_query = f"SELECT 1 AS dry_run FROM {table} LIMIT 1"
    return {
        "http_status": 200,
        "elapsed_ms": 0.0,
        "body": {
            "intent": "ui_route" if expected_mode == "ui_route" else "chat_qa",
            "mode": "sql_result" if expected_tool == "sql_query" else expected_mode,
            "content": "dry-run response",
            "markdown": "dry-run response",
            "answer": "dry-run response",
            "sources": [],
            "sql_query": sql_query,
            "sql_result": {"rows": [{"dry_run": 1}] if sql_query else [], "row_count": 1 if sql_query else 0},
            "data": {"rows": [{"dry_run": 1}] if sql_query else []},
            "clarification_needed": expected_mode == "clarify",
            "metadata": {
                "answer_mode": expected_mode,
                "capability": expected_route,
                "bound_slots": {"tables": tables, "filters": case.get("expected_filters") or []} if expected_tool == "sql_query" else {},
                "plan_summary": {
                    "tool": expected_tool,
                    "task_type": case.get("expected_shape") or "",
                    "tables": tables,
                    "filters": case.get("expected_filters") or [],
                    "select": case.get("expected_select") or [],
                    "group_by": case.get("expected_group_by") or [],
                    "aggregations": case.get("expected_aggregations") or [],
                },
                "timings_ms": {"route": 0.0, "retrieval": 0.0, "llm": 0.0, "db": 0.0, "synthesis": 0.0},
                "row_count": 1 if sql_query else 0,
                "display_limit": 1 if sql_query else 0,
            },
        },
        "environment_error": None,
        "exception": None,
    }


def _actual_route(body: dict[str, Any]) -> str | None:
    metadata = body.get("metadata") or {}
    trace = metadata.get("pipeline_trace") or {}
    plan = _best_plan(metadata)
    answer_mode = metadata.get("answer_mode")
    if metadata.get("capability"):
        return metadata.get("capability")
    capability = trace.get("capability_decision") or {}
    if isinstance(capability, dict) and capability.get("capability"):
        return capability.get("capability")
    if plan.get("tool") == "sql_query" or answer_mode in SQL_FAMILY_MODES:
        return "database_query"
    if body.get("mode") == "ui_route" or body.get("intent") == "ui_route":
        return "frontend_navigation"
    if answer_mode == "product_help":
        return "product_help"
    if answer_mode in {"concept_answer", "llm_plan_text"}:
        return "concept_answer"
    if body.get("mode") == "clarify":
        return "ambiguous_capability"
    return None


def _extract_sql_columns(sql: str) -> set[str]:
    return set(re.findall(r'"([^"]+)"', sql or ""))


def _extract_sql_tables(sql: str) -> set[str]:
    found = set()
    for table in VALID_TABLES:
        if re.search(r"\b" + re.escape(table) + r"\b", sql or "", re.IGNORECASE):
            found.add(table)
    return found


def _split_union_branches(sql: str) -> list[str]:
    return [part.strip(" ()\n\r\t") for part in re.split(r"\bUNION\s+ALL\b", sql or "", flags=re.IGNORECASE) if part.strip()]


def _extract_branch_table(branch: str) -> str | None:
    match = re.search(r'\bFROM\s+"?([A-Za-z_][A-Za-z0-9_]*)"?\b', branch or "", re.IGNORECASE)
    if not match:
        return None
    table = match.group(1).lower()
    return table if table in VALID_TABLES else None


def _extract_branch_select(branch: str) -> str:
    matches = list(re.finditer(r"\bSELECT\s+(?:DISTINCT\s+)?(?P<select>[\s\S]*?)\s+\bFROM\b", branch or "", re.IGNORECASE))
    return matches[-1].group("select") if matches else ""


def _select_aliases(select_sql: str) -> set[str]:
    return set(re.findall(r'\bAS\s+"([^"]+)"', select_sql or "", re.IGNORECASE))


def _null_padded_aliases(select_sql: str) -> set[str]:
    return set(re.findall(r'\bNULL\s+AS\s+"([^"]+)"', select_sql or "", re.IGNORECASE))


def _sql_columns_valid(sql: str) -> tuple[bool, str]:
    base_aliases = {
        "count", "source", "Source Table", "__cohort__", "table_name",
        "avg_value", "row_count", "record_count", "entry_count", "rank",
    }

    checked_branch = False
    for branch in _split_union_branches(sql):
        table = _extract_branch_table(branch)
        if not table:
            continue
        checked_branch = True
        select_sql = _extract_branch_select(branch)
        aliases = base_aliases | _select_aliases(select_sql)
        invalid = _extract_sql_columns(select_sql) - TABLE_COLUMNS.get(table, set()) - aliases - _null_padded_aliases(select_sql)
        if invalid:
            return False, f"invalid_columns:{table}:{sorted(invalid)}"
    if checked_branch:
        return True, "columns_valid"

    tables = _extract_sql_tables(sql)
    aliases = base_aliases | set(re.findall(r'\bAS\s+"([^"]+)"', sql or "", re.IGNORECASE))
    for table in tables:
        invalid = _extract_sql_columns(sql) - TABLE_COLUMNS.get(table, set()) - aliases
        if invalid:
            invalid = invalid - _null_padded_aliases(sql)
        if invalid:
            return False, f"invalid_columns:{table}:{sorted(invalid)}"
    return True, "columns_valid"


def _normalize_answer_mode(mode: str | None) -> str:
    value = str(mode or "").strip()
    if value == "llm_plan_text":
        return "concept_answer"
    return value


def _best_plan(metadata: dict[str, Any]) -> dict[str, Any]:
    trace = metadata.get("pipeline_trace") or {}
    for candidate in (
        metadata.get("plan_summary"),
        trace.get("validated_plan"),
        trace.get("llm_plan"),
        trace.get("plan_summary"),
    ):
        if isinstance(candidate, dict) and candidate:
            return candidate
    return {}


def _bound_slots(metadata: dict[str, Any]) -> dict[str, Any]:
    trace = metadata.get("pipeline_trace") or {}
    for candidate in (metadata.get("bound_slots"), trace.get("bound_slots")):
        if isinstance(candidate, dict) and candidate:
            return candidate
    return {}


def _trace_observability(case: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    expected = case.get("expected_trace") or {}
    metadata = body.get("metadata") or {}
    plan = _best_plan(metadata)
    observed = {
        "has_plan_summary": bool(plan),
        "has_timings": bool(metadata.get("timings_ms")),
        "has_slot_fixes": metadata.get("slot_fixes_state") in {"no_fix_needed", "fixes_applied"} or bool(metadata.get("slot_fixes")),
        "has_row_count": "row_count" in metadata,
        "has_display_limit": "display_limit" in metadata,
        "response_fields": [field for field in (expected.get("response") or {}).get("required_fields", []) if field in body],
    }
    missing = {
        "plan_summary": [],
        "timings_ms": [],
        "slot_fixes": [],
        "response_fields": [field for field in (expected.get("response") or {}).get("required_fields", []) if field not in body],
    }
    if expected.get("plan_summary"):
        missing["plan_summary"] = [field for field in expected.get("plan_summary") if field not in plan]
    if expected.get("timings"):
        timings = metadata.get("timings_ms") or {}
        missing["timings_ms"] = [field for field in expected.get("timings") if field not in timings]
    if expected.get("bound_slots") and not _bound_slots(metadata) and not plan:
        missing["slot_fixes"] = ["bound_slots"]
    return {"expected": expected, "observed": observed, "missing": missing}


def _contains_filter(filters: list[dict[str, Any]], expected: dict[str, Any]) -> bool:
    for actual in filters:
        if expected.get("column") and actual.get("column") != expected.get("column"):
            continue
        if expected.get("operator") and actual.get("operator") != expected.get("operator"):
            continue
        if "value" in expected:
            actual_value = str(actual.get("value"))
            expected_value = str(expected.get("value"))
            if expected.get("column") == "Target Gene":
                if actual_value.lower() != expected_value.lower():
                    continue
            elif expected.get("column") == "Pest Developmental Stage":
                stage_aliases = {
                    "larva": {"larva", "larva/nymph"},
                    "nymph": {"nymph", "larva/nymph"},
                }
                expected_norm = expected_value.lower()
                actual_norm = actual_value.lower()
                if actual_norm != expected_norm and actual_norm not in stage_aliases.get(expected_norm, set()):
                    continue
            elif actual_value != expected_value:
                continue
        return True
    return False


def _negative_hits(case: dict[str, Any], body: dict[str, Any], error_text: str) -> list[str]:
    metadata = body.get("metadata") or {}
    haystack = json.dumps(body, ensure_ascii=False).lower() + " " + str(error_text or "").lower()
    actual_error_code = str(body.get("error_code") or body.get("code") or "").lower()
    actual_answer_mode = str(metadata.get("answer_mode") or body.get("mode") or "").lower()
    hits = []
    for assertion in case.get("negative_assertions") or []:
        needle = str(assertion).lower()
        if needle == "prompt_text_answer_for_database_query":
            if case.get("expected_route") == "database_query" and metadata.get("answer_mode") in {"concept_answer", "llm_plan_text"}:
                hits.append(assertion)
        elif needle in {"planner_error", "internal_error"}:
            if actual_error_code == needle or actual_answer_mode == needle:
                hits.append(assertion)
        elif needle in haystack:
            hits.append(assertion)
    return hits


def _score_case(case: dict[str, Any], raw: dict[str, Any]) -> dict[str, Any]:
    body = raw.get("body") or {}
    metadata = body.get("metadata") or {}
    plan = _best_plan(metadata)
    sql = body.get("sql_query") or body.get("sql") or ""
    body_error = body.get("error") or body.get("error_code") or body.get("code") or raw.get("exception")
    env_error = raw.get("environment_error")
    trace = case.get("expected_trace") or {}
    failures: list[str] = []
    unknowns: list[str] = []

    actual_route = _actual_route(body)
    route_pass = None if not case.get("expected_route") else actual_route == case.get("expected_route")
    if route_pass is False:
        failures.append(f"route:expected={case.get('expected_route')},actual={actual_route}")

    expected_answer_mode = case.get("expected_answer_mode")
    actual_answer_mode = _normalize_answer_mode(metadata.get("answer_mode") or body.get("mode"))
    expected_filters = case.get("expected_filters") or []
    bound_slots = _bound_slots(metadata)
    actual_filters = list(plan.get("filters") or metadata.get("filters") or bound_slots.get("filters") or [])
    index_pass = None
    slot_pass = None
    if expected_filters:
        if not actual_filters and not bound_slots:
            index_pass = False
            slot_pass = False
            failures.append("slot:index_or_bound_filters_not_observable")
        else:
            index_pass = True
            slot_pass = all(_contains_filter(actual_filters, f) for f in expected_filters)
            if not slot_pass:
                failures.append(f"slot:expected_filters_missing:{expected_filters}")
    elif expected_answer_mode in SQL_FAMILY_MODES:
        index_pass = True
        slot_pass = True
    else:
        unknowns.extend(["index_pass", "slot_pass"])

    shape_pass = None if not case.get("expected_shape") else plan.get("task_type") == case.get("expected_shape")
    if shape_pass is False:
        failures.append(f"shape:expected={case.get('expected_shape')},actual={plan.get('task_type')}")

    plan_checks = []
    if expected_answer_mode in SQL_FAMILY_MODES or case.get("expected_tool") == "sql_query":
        expected_tool = case.get("expected_tool") or "sql_query"
        plan_checks.append(plan.get("tool") == expected_tool or actual_answer_mode in SQL_FAMILY_MODES)
    expected_tables = set(case.get("expected_tables") or [])
    actual_tables = set(plan.get("tables") or metadata.get("tables") or bound_slots.get("tables") or [])
    if expected_tables and (expected_answer_mode in SQL_FAMILY_MODES or case.get("expected_tool") == "sql_query"):
        plan_checks.append(expected_tables.issubset(actual_tables) or expected_tables.issubset(_extract_sql_tables(sql)))
    if expected_answer_mode in SQL_FAMILY_MODES or case.get("expected_tool") == "sql_query":
        selects_all = re.search(r"\bSELECT\s+(?:DISTINCT\s+)?\*", sql or "", re.IGNORECASE) is not None
        for column in case.get("expected_select") or []:
            plan_checks.append(selects_all or column in (plan.get("select") or []) or f'"{column}"' in sql)
        for column in case.get("expected_group_by") or []:
            plan_checks.append(column in (plan.get("group_by") or []) or re.search(r'GROUP BY[\s\S]*"' + re.escape(column) + r'"', sql or "", re.IGNORECASE) is not None)
    plan_pass = all(plan_checks) if plan_checks else None
    if plan_pass is False:
        failures.append("plan:expected_tool_tables_or_columns_missing")

    sql_pass = None
    if case.get("expected_tool") == "sql_query":
        if not sql:
            if actual_answer_mode == "multi_sql_result" and plan.get("tool") == "sql_query":
                sql_pass = True
            else:
                sql_pass = False
                failures.append("sql:missing_sql_query")
        else:
            sql_pass, sql_reason = _sql_columns_valid(sql)
            if not sql_pass:
                failures.append(f"sql:{sql_reason}")
    else:
        unknowns.append("sql_pass")

    response_pass = True
    if body_error or body.get("mode") == "error":
        response_pass = False
        failures.append(f"response:error:{body_error}")
    if expected_answer_mode:
        if expected_answer_mode == "concept_answer":
            if actual_answer_mode not in {"concept_answer", "llm_plan_text"}:
                response_pass = False
                failures.append(f"response:answer_mode expected={expected_answer_mode},actual={actual_answer_mode}")
        elif expected_answer_mode == "sql_result":
            if actual_answer_mode not in SQL_FAMILY_MODES:
                response_pass = False
                failures.append(f"response:answer_mode expected={expected_answer_mode},actual={actual_answer_mode}")
        elif actual_answer_mode != expected_answer_mode:
            response_pass = False
            failures.append(f"response:answer_mode expected={expected_answer_mode},actual={actual_answer_mode}")
    for field in (trace.get("response") or {}).get("required_fields", []):
        if actual_answer_mode == "multi_sql_result" and field in {"sql_query", "sql_result"}:
            continue
        if field not in body:
            response_pass = False
            failures.append(f"response:missing_field:{field}")

    neg_hits = _negative_hits(case, body, str(body_error or ""))
    if neg_hits:
        response_pass = False
        failures.append(f"negative_assertions:{neg_hits}")

    scores = {
        "route_pass": route_pass,
        "index_pass": index_pass,
        "slot_pass": slot_pass,
        "shape_pass": shape_pass,
        "plan_pass": plan_pass,
        "sql_pass": sql_pass,
        "response_pass": response_pass,
    }
    considered = [value for value in scores.values() if value is not None]
    business_pass = bool(considered) and all(considered) and not env_error
    first_failure_layer = None
    for field in SCORED_FIELDS:
        if scores.get(field) is False:
            first_failure_layer = field.replace("_pass", "")
            break

    return {
        **scores,
        "overall_pass": business_pass,
        "first_failure_layer": first_failure_layer,
        "validation_errors": failures,
        "unknown_scores": unknowns,
        "actual_route": actual_route,
        "actual_tool": plan.get("tool"),
        "actual_shape": plan.get("task_type"),
        "actual_answer_mode": actual_answer_mode,
        "actual_tables": sorted(actual_tables),
        "trace_observability": _trace_observability(case, body),
        "environment_error": env_error,
    }


def run_case(args: tuple[int, dict[str, Any], argparse.Namespace]) -> tuple[int, dict[str, Any]]:
    index, case, ns = args
    raw = _dry_case(case) if ns.dry_run else _post_case(
        case,
        ns.base_url,
        ns.timeout,
        ns.actor_prefix,
        plan_only=ns.plan_only,
    )
    if ns.plan_only:
        return index, _plan_generation_result(case, raw)
    score = _score_case(case, raw)
    body = raw.get("body") or {}
    metadata = body.get("metadata") or {}
    plan = _best_plan(metadata)
    result = {
        "id": case["id"],
        "group": case.get("group"),
        "layer": case.get("layer"),
        "question": case.get("question"),
        "fault_targets": case.get("fault_targets") or [],
        "http_status": raw.get("http_status"),
        "elapsed_ms": raw.get("elapsed_ms"),
        "content_excerpt": str(body.get("markdown") or body.get("content") or body.get("message") or "")[:300],
        "error": body.get("error") or body.get("error_code") or raw.get("exception"),
        "sql_query": body.get("sql_query") or "",
        "metadata_summary": {
            "answer_mode": metadata.get("answer_mode"),
            "capability": metadata.get("capability"),
            "plan_summary": plan,
            "slot_fixes": metadata.get("slot_fixes"),
            "slot_fixes_state": metadata.get("slot_fixes_state"),
            "validation_errors": metadata.get("validation_errors"),
            "repair_attempted": metadata.get("repair_attempted"),
            "repair_status": metadata.get("repair_status"),
            "sql_compile_status": metadata.get("sql_compile_status"),
            "timings_ms": metadata.get("timings_ms"),
            "row_count": metadata.get("row_count"),
            "display_limit": metadata.get("display_limit"),
        },
        "trace_observability": score.get("trace_observability"),
        **score,
    }
    return index, result


def _summarize(results: list[dict[str, Any]]) -> dict[str, Any]:
    business = [r for r in results if not r.get("environment_error")]
    pass_count = sum(1 for r in business if r.get("overall_pass"))
    by_layer: dict[str, dict[str, int]] = {}
    by_fault: dict[str, int] = {}
    for result in results:
        layer = result.get("layer") or "unknown"
        stats = by_layer.setdefault(layer, {"total": 0, "pass": 0, "fail": 0, "environment_error": 0})
        stats["total"] += 1
        if result.get("environment_error"):
            stats["environment_error"] += 1
        elif result.get("overall_pass"):
            stats["pass"] += 1
        else:
            stats["fail"] += 1
            for target in result.get("fault_targets") or []:
                by_fault[target] = by_fault.get(target, 0) + 1
    for stats in by_layer.values():
        denom = max(stats["pass"] + stats["fail"], 1)
        stats["pass_rate_pct"] = round(stats["pass"] / denom * 100, 1)
    return {
        "business_case_count": len(business),
        "environment_error_count": len(results) - len(business),
        "pass_count": pass_count,
        "fail_count": len(business) - pass_count,
        "pass_rate_pct": round(pass_count / max(len(business), 1) * 100, 1),
        "by_layer": by_layer,
        "trace_coverage": {
            "cases_with_plan_summary": sum(1 for r in results if r.get("trace_observability", {}).get("observed", {}).get("has_plan_summary")),
            "cases_with_timings": sum(1 for r in results if r.get("trace_observability", {}).get("observed", {}).get("has_timings")),
            "cases_with_slot_fixes": sum(1 for r in results if r.get("trace_observability", {}).get("observed", {}).get("has_slot_fixes")),
        },
        "by_fault_target_failures": dict(sorted(by_fault.items(), key=lambda item: (-item[1], item[0]))),
        "failures": [
            {
                "id": r["id"],
                "layer": r.get("layer"),
                "first_failure_layer": r.get("first_failure_layer"),
                "fault_targets": r.get("fault_targets"),
                "validation_errors": r.get("validation_errors"),
                "elapsed_ms": r.get("elapsed_ms"),
                "actual_route": r.get("actual_route"),
                "actual_tool": r.get("actual_tool"),
                "actual_shape": r.get("actual_shape"),
                "actual_answer_mode": r.get("actual_answer_mode"),
            }
            for r in results
            if not r.get("overall_pass") or r.get("environment_error")
        ],
    }


def _summarize_plan_only(results: list[dict[str, Any]]) -> dict[str, Any]:
    plan_cases = [r for r in results if r.get("plan_generation_applicable") and not r.get("environment_error")]
    errors = [r for r in results if r.get("environment_error")]
    prototype = [r for r in plan_cases if r.get("planner_source") == "prototype_v1"]
    legacy = [r for r in plan_cases if r.get("planner_source") == "legacy_fallback"]
    other = [r for r in plan_cases if r.get("planner_source") not in {"prototype_v1", "legacy_fallback"}]
    return {
        "plan_generation_case_count": len(plan_cases),
        "plan_generation_applicable_count": len(plan_cases),
        "prototype_v1_count": len(prototype),
        "legacy_fallback_count": len(legacy),
        "other_planner_source_count": len(other),
        "legacy_fallback_rate_among_plan_cases_pct": round(len(legacy) / max(len(plan_cases), 1) * 100, 1),
        "legacy_fallback_rate_overall_pct": round(len(legacy) / max(len(results), 1) * 100, 1),
        "not_applicable_count": len(results) - len(plan_cases) - len(errors),
        "environment_error_count": len(errors),
        "planner_failure_reasons": {
            reason: sum(1 for r in plan_cases if r.get("planner_failure_reason") == reason)
            for reason in sorted({r.get("planner_failure_reason") for r in plan_cases if r.get("planner_failure_reason")})
        },
        "by_plan_type": {
            plan_type: sum(1 for r in plan_cases if r.get("plan_type") == plan_type)
            for plan_type in sorted({r.get("plan_type") for r in plan_cases if r.get("plan_type")})
        },
        "by_executor_source": {
            source: sum(1 for r in plan_cases if r.get("executor_source") == source)
            for source in sorted({r.get("executor_source") for r in plan_cases if r.get("executor_source")})
        },
        "failures": [
            {
                "id": r["id"],
                "layer": r.get("layer"),
                "planner_source": r.get("planner_source"),
                "planner_failure_reason": r.get("planner_failure_reason"),
                "plan_type": r.get("plan_type"),
                "subplan_count": r.get("subplan_count"),
                "actual_mode": r.get("actual_mode"),
                "elapsed_ms": r.get("elapsed_ms"),
            }
            for r in results
            if r.get("planner_source") == "legacy_fallback" or r.get("environment_error")
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Run AI assistant accuracy probe v13")
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL)
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES_PATH)
    parser.add_argument("--workers", type=int, default=DEFAULT_WORKERS)
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT)
    parser.add_argument("--actor-prefix", default=DEFAULT_ACTOR_PREFIX)
    parser.add_argument("--dry-run", action="store_true", help="Validate case schema and exercise runner without HTTP calls")
    parser.add_argument("--limit", type=int, default=0, help="Optional first N cases for runner smoke tests")
    parser.add_argument("--case-id", default="", help="Comma-separated case ids, e.g. V13-083,V13-092")
    parser.add_argument("--layer", default="", help="Comma-separated layers, e.g. T7,T8")
    parser.add_argument("--fault-target", default="", help="Comma-separated fault target tags")
    parser.add_argument("--out", type=Path, default=None, help="Output JSON path. Defaults to a temp smoke file.")
    parser.add_argument("--no-write", action="store_true", help="Run without writing a result JSON file")
    parser.add_argument("--plan-only", action="store_true", help="Stop after plan generation and only report planner source")
    ns = parser.parse_args()

    suite = load_suite(ns.cases)
    errors = validate_suite(suite)
    if errors:
        for error in errors:
            print(f"SCHEMA ERROR: {error}", file=sys.stderr)
        return 2

    cases = list(suite["cases"])
    cases = _filter_cases(cases, ns)
    if ns.limit:
        cases = cases[: ns.limit]
    if not cases:
        print("No cases selected.", file=sys.stderr)
        return 2

    mode_label = "plan-only" if ns.plan_only else "full-chain"
    print(f"v13 accuracy probe: {len(cases)} cases, workers={ns.workers}, dry_run={ns.dry_run}, mode={mode_label}")
    results: list[dict[str, Any] | None] = [None] * len(cases)
    start = time.perf_counter()
    with ThreadPoolExecutor(max_workers=ns.workers) as pool:
        futures = {
            pool.submit(run_case, (idx, case, ns)): idx
            for idx, case in enumerate(cases)
        }
        done = 0
        for future in as_completed(futures):
            idx, result = future.result()
            results[idx] = result
            done += 1
            if ns.plan_only:
                status = result.get("planner_source") or ("ENV:" + str(result.get("environment_error")) if result.get("environment_error") else "NA")
                print(
                    f"[{done}/{len(cases)}] {result['id']} {result['elapsed_ms']}ms {status} "
                    f"type={result.get('plan_type')} subplans={result.get('subplan_count')} "
                    f"stage={result.get('last_stage')} reason={result.get('planner_failure_reason')}"
                )
            else:
                status = "PASS" if result.get("overall_pass") else "FAIL"
                if result.get("environment_error"):
                    status = f"ENV:{result['environment_error']}"
                print(
                    f"[{done}/{len(cases)}] {result['id']} {result['elapsed_ms']}ms {status} "
                    f"route={result.get('actual_route')} shape={result.get('actual_shape')} "
                    f"first={result.get('first_failure_layer')}"
                )

    final_results = [r for r in results if r is not None]
    summary = _summarize_plan_only(final_results) if ns.plan_only else _summarize(final_results)
    output = {
        "version": suite.get("version", "v13"),
        "generated_at": datetime.now(timezone(timedelta(hours=8))).isoformat(),
        "case_count": len(final_results),
        "workers": ns.workers,
        "actor_prefix": ns.actor_prefix,
        "dry_run": ns.dry_run,
        "plan_only": ns.plan_only,
        "elapsed_seconds": round(time.perf_counter() - start, 2),
        **summary,
        "results": final_results,
    }
    out_path = ns.out or _default_smoke_out_path()
    if ns.no_write:
        print("Result JSON not written (--no-write).")
    else:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(output, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"Saved {out_path}")
    if ns.plan_only:
        print(
            "Legacy fallback rate: "
            f"{summary['legacy_fallback_rate_among_plan_cases_pct']}% "
            f"({summary['legacy_fallback_count']}/{summary['plan_generation_case_count']})"
        )
    else:
        print(f"Business pass rate: {summary['pass_rate_pct']}% ({summary['pass_count']}/{summary['business_case_count']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
