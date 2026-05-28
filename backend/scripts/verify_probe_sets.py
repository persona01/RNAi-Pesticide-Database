from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any


SCRIPT_DIR = Path(__file__).resolve().parent
BACKEND_DIR = SCRIPT_DIR.parent
ROOT_DIR = BACKEND_DIR.parent
sys.path.append(str(BACKEND_DIR))

from runtime_env import load_backend_env  # noqa: E402

load_backend_env()

from services.ai_service import _components  # noqa: E402
from services.query_shape_resolver import Operation  # noqa: E402
from services.clarification_gate import ClarificationGate  # noqa: E402
from services.capability_router import CapabilityRouter  # noqa: E402
from services.hybrid_retriever import IntentRoute  # noqa: E402
from services.trusted_slot_binder import TrustedSlotBinder  # noqa: E402
from services.analytic_intent import AnalyticIntentResolver  # noqa: E402


DEFAULT_CASES = [
    ROOT_DIR / "docs" / "query_test" / "complex_logic_probe_cases.json",
    ROOT_DIR / "docs" / "query_test" / "rare_pest_gene_probe_cases.json",
]
SQL_SUB_CAPABILITIES = {"record_lookup", "evidence_lookup", "aggregate_query"}


def load_cases(paths: list[Path]) -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []
    for path in paths:
        with path.open("r", encoding="utf-8") as f:
            items = json.load(f)
        for item in items:
            item = dict(item)
            item["_source"] = str(path)
            cases.append(item)
    return cases


def evaluate_case(case: dict[str, Any]) -> dict[str, Any]:
    retriever, validator, executor, synthesizer, skeleton_builder, decomposer, scheduler, result_normalizer = _components()
    del validator, executor, synthesizer, decomposer, scheduler, result_normalizer

    query = case["question"]
    start = time.perf_counter()
    capability_decision = CapabilityRouter().decide(query)
    intent = IntentRoute.QUERY if capability_decision.requires_sql else IntentRoute.ANSWER
    if capability_decision.capability == "product_help":
        intent = IntentRoute.HELP
    elif capability_decision.capability == "frontend_navigation":
        intent = IntentRoute.NAVIGATE
    hints = retriever.extract_hints(query, include_patterns=capability_decision.requires_sql)
    route_hints = {
        "capability_decision": {
            "capability": capability_decision.capability,
            "confidence": capability_decision.confidence,
            "reason": capability_decision.reason,
            "requires_sql": capability_decision.requires_sql,
            "tables": list(capability_decision.tables or []),
            "evidence": list(capability_decision.evidence or []),
        }
    }
    context = retriever.retrieve(query, intent, hints)
    sub_capability = None
    if capability_decision.requires_sql:
        sub_capability = CapabilityRouter().route(query, hints)
        route_hints["sub_capability"] = {
            "capability": sub_capability.capability,
            "confidence": sub_capability.confidence,
            "reason": sub_capability.reason,
            "tables": list(sub_capability.tables or []),
        }
        bound_slots = TrustedSlotBinder().bind(query, hints, sub_capability)
        hints["capability_result"] = sub_capability
        hints["bound_slots"] = bound_slots
        if bound_slots.trusted_species:
            hints.setdefault("entity_hints", {})["species_candidates"] = list(bound_slots.trusted_species)
            hints["entity_hints"]["resolved_entities"] = list(bound_slots.trusted_species)
        else:
            hints.setdefault("entity_hints", {})["species_candidates"] = []
            hints["entity_hints"]["resolved_entities"] = []
        hints["semantic_ir"] = AnalyticIntentResolver().resolve(query, hints)
        scope = skeleton_builder.resolve_scope(query, hints)
        skeleton = skeleton_builder.build(query, hints)
        decision = ClarificationGate().evaluate(query, skeleton, hints)
        actual_shape = getattr(skeleton.operation, "value", str(skeleton.operation))
        actual_tables = list(skeleton.tables or [])
        scope_reason = scope.reason
        scope_tables = list(scope.tables or [])
    else:
        decision = type("Decision", (), {"required": False, "reason_code": None})()
        actual_shape = "navigate" if capability_decision.capability == "frontend_navigation" else "explain"
        actual_tables = list(capability_decision.tables or [])
        scope_reason = ""
        scope_tables = []
    elapsed_ms = round((time.perf_counter() - start) * 1000, 2)

    actual_route = getattr(intent, "value", str(intent))
    mismatch = []
    expected_capability = case.get("expected_capability")
    actual_capability_target = capability_decision.capability
    if expected_capability in SQL_SUB_CAPABILITIES and sub_capability is not None:
        actual_capability_target = sub_capability.capability
    if expected_capability and actual_capability_target != expected_capability:
        mismatch.append(f"capability={actual_capability_target} expected={expected_capability}")
    compare_route_shape = case.get("group") != "clarification_boundary"
    if case.get("expected_route") == "unknown" or case.get("expected_shape") == "unknown":
        compare_route_shape = False
    if compare_route_shape and actual_route != case["expected_route"]:
        mismatch.append(f"route={actual_route} expected={case['expected_route']}")
    if compare_route_shape and actual_shape != case["expected_shape"]:
        mismatch.append(f"shape={actual_shape} expected={case['expected_shape']}")
    expected_tables = case.get("expected_tables") or []
    if compare_route_shape and expected_tables and actual_tables != expected_tables:
        mismatch.append(f"tables={actual_tables} expected={expected_tables}")
    expected_clarification = case.get("expected_clarification")
    if expected_clarification is None:
        expected_clarification = case.get("expected_shape") == "clarify"
    if expected_clarification and not decision.required:
        mismatch.append("clarification not triggered")
    if not expected_clarification and decision.required:
        mismatch.append(f"unexpected clarification: {decision.reason_code}")

    failure_layer = ""
    if mismatch:
        if expected_clarification and not decision.required or (not expected_clarification and decision.required):
            failure_layer = "clarification"
        elif expected_capability in SQL_SUB_CAPABILITIES and sub_capability is not None and sub_capability.capability != expected_capability:
            failure_layer = "sub_capability"
        elif compare_route_shape and actual_shape != case["expected_shape"]:
            failure_layer = "shape"
        elif compare_route_shape and expected_tables and actual_tables != expected_tables:
            failure_layer = "scope"
        elif expected_capability and actual_capability_target != expected_capability:
            failure_layer = "capability"
        elif compare_route_shape and actual_route != case["expected_route"]:
            failure_layer = "probe_contract"
        else:
            failure_layer = "probe_contract"

    return {
        "id": case["id"],
        "group": case.get("group"),
        "source": case.get("_source"),
        "question": query,
        "expected_route": case["expected_route"],
        "expected_shape": case["expected_shape"],
        "capability": capability_decision.capability,
        "sub_capability": getattr(sub_capability, "capability", "") if sub_capability else "",
        "requires_sql": capability_decision.requires_sql,
        "capability_reason": capability_decision.reason,
        "actual_route": actual_route,
        "actual_shape": actual_shape,
        "actual_tables": actual_tables,
        "clarify_required": decision.required,
        "clarify_reason": decision.reason_code,
        "scope_reason": scope_reason,
        "scope_tables": scope_tables,
        "shape_layer": (hints.get("semantic_ir").diagnostics.get("shape_source") if hints.get("semantic_ir") else ""),
        "task_frame": (hints.get("semantic_ir").diagnostics.get("task_frame") if hints.get("semantic_ir") else {}),
        "scope_policy": (hints.get("semantic_ir").scope_policy if hints.get("semantic_ir") else ""),
        "slot_diagnostics": (hints.get("semantic_ir").diagnostics if hints.get("semantic_ir") else {}),
        "failure_layer": failure_layer,
        "elapsed_ms": elapsed_ms,
        "route_hints": route_hints,
        "pattern_count": len(context.get("pattern_candidates") or []),
        "ok": not mismatch,
        "mismatch": mismatch,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Run deterministic regression checks for probe sets.")
    parser.add_argument("--cases", action="append", type=Path, help="JSON case file to run. Can be repeated.")
    parser.add_argument("--output", type=Path, default=ROOT_DIR / "docs" / "query_test" / "probe_test_results.json")
    args = parser.parse_args()

    case_paths = args.cases or DEFAULT_CASES
    cases = load_cases(case_paths)
    if not cases:
        print("No probe cases found.")
        return 1

    results = [evaluate_case(case) for case in cases]
    passed = [item for item in results if item["ok"]]
    failed = [item for item in results if not item["ok"]]

    payload = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "case_count": len(results),
        "pass_count": len(passed),
        "fail_count": len(failed),
        "results": results,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"Probe sets: {len(results)} cases, pass={len(passed)}, fail={len(failed)}")
    for item in failed[:20]:
        print(
            f"[FAIL] {item['id']} route={item['actual_route']} shape={item['actual_shape']} "
            f"clarify={item['clarify_required']} reason={'; '.join(item['mismatch'])}"
        )
    if not failed:
        print("All probe cases matched expected route/shape/clarify behavior.")
    return 0 if not failed else 2


if __name__ == "__main__":
    raise SystemExit(main())
