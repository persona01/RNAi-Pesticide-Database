from __future__ import annotations

import argparse
import copy
import json
import math
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


SCRIPT_DIR = Path(__file__).resolve().parent
BACKEND_DIR = SCRIPT_DIR.parent
ROOT_DIR = BACKEND_DIR.parent
QUERY_TEST_DIR = ROOT_DIR / "docs" / "query_test"
sys.path.append(str(BACKEND_DIR))

from services.semantic_frame_policy import (  # noqa: E402
    DEFAULT_POLICY_WEIGHTS,
    POLICY_HARD_CONSTRAINTS,
    CapabilityPolicy,
)


CAPABILITIES = (
    "database_query",
    "concept_answer",
    "product_help",
    "frontend_navigation",
    "ambiguous_capability",
)
UNSUPPORTED_LABEL = "unsupported"
DEFAULT_RESULTS = QUERY_TEST_DIR / "semantic_frame_policy_probe_results_v9.json"
DEFAULT_REVIEW = QUERY_TEST_DIR / "semantic_frame_policy_deepseek_review_v9.json"
DEFAULT_OUTPUT = QUERY_TEST_DIR / "semantic_policy_weight_calibration_v9.json"
DEFAULT_REPORT = QUERY_TEST_DIR / "semantic_policy_weight_calibration_report_v9.md"
HIGH_RISK_GROUPS = {
    "concept_boundary",
    "multilingual_and_alias",
    "output_target_ambiguity",
    "product_and_navigation_boundary",
}


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _capability(label: str | None) -> str | None:
    if not label:
        return None
    if label == UNSUPPORTED_LABEL:
        return "ambiguous_capability"
    if label in CAPABILITIES:
        return label
    return None


def _review_map(review_payload: dict[str, Any]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for batch in review_payload.get("reviews") or []:
        review = batch.get("review") or {}
        for item in review.get("reviews") or []:
            case_id = str(item.get("id") or "")
            if case_id:
                out[case_id] = item
    return out


def _feature_events(frame: dict[str, Any]) -> list[tuple[str, float]]:
    signals = frame.get("structured_signals") or {}
    record = signals.get("record_grounding") or {}
    concept = signals.get("concept_grounding") or {}
    operations = {str(item.get("value")) for item in frame.get("operations") or []}
    ambiguity_flags = set(frame.get("ambiguity_flags") or [])
    events: list[tuple[str, float]] = [("base.ambiguous_capability", 1.0)]

    if "product_help" in operations:
        events.append(("product_help_operation", 1.0))
    if "navigate" in operations:
        events.append(("navigate_operation", 1.0))
    for key in ("schema_fields", "entities", "values", "tables", "explicit_record_language", "mixed_language_database_terms"):
        if record.get(key):
            events.append((key, 1.0))
    data_operations = operations & {"list", "count", "compare", "distribution", "rank", "correlate"}
    if data_operations:
        events.append(("data_operations", 1.0))
        events.append(("data_operation_extra", float(min(4, len(data_operations)))))
    if frame.get("relations"):
        events.append(("relations", 1.0))
    if frame.get("requested_outputs"):
        events.append(("requested_outputs", 1.0))
    if concept.get("concept_cue"):
        events.append(("concept_cue", 1.0))
    if concept.get("pure_concept"):
        events.append(("pure_concept", 1.0))
        if not record.get("explicit_record_language"):
            events.append(("pure_concept_without_record_grounding", 1.0))
    if concept.get("negative_database_cue"):
        events.append(("negative_database_cue", 1.0))
    if record.get("explicit_record_language") and concept.get("concept_cue"):
        events.append(("concept_record_conflict", 1.0))
    if concept.get("concept_cue") and not record.get("explicit_record_language"):
        events.append(("concept_without_record_grounding", 1.0))

    if "ambiguous_requested_output" in ambiguity_flags and not frame.get("requested_outputs"):
        events.append(("ambiguous_requested_output", 1.0))
    if "missing_target_pest" in ambiguity_flags and not any(item.get("role") == "Target Pest" for item in frame.get("entities") or []):
        events.append(("missing_target_pest", 1.0))
    if "ambiguous_analysis_goal" in ambiguity_flags and not signals.get("has_strong_data_surface"):
        events.append(("ambiguous_analysis_goal", 1.0))
    if "external_knowledge_required" in ambiguity_flags:
        events.append(("external_knowledge_required", 1.0))
    if not any(record.values()) and not concept.get("concept_cue") and not operations:
        events.append(("no_clear_grounding", 1.0))
    if record.get("schema_fields") and not signals.get("has_data_operation") and not record.get("explicit_record_language") and not frame.get("values"):
        events.append(("database_terms_without_operation", 1.0))
    return events


def _score(events: list[tuple[str, float]], weights: dict[str, dict[str, float]]) -> dict[str, float]:
    scores = {capability: 0.0 for capability in CAPABILITIES}
    for feature, scale in events:
        for capability, value in (weights.get(feature) or {}).items():
            if capability in scores:
                scores[capability] += float(value) * scale
    return {key: round(value, 4) for key, value in scores.items()}


def _predict(events: list[tuple[str, float]], weights: dict[str, dict[str, float]]) -> str:
    scores = _score(events, weights)
    ordered = sorted(scores.items(), key=lambda item: (-item[1], item[0]))
    capability, top_score = ordered[0]
    runner_up = ordered[1][1] if len(ordered) > 1 else 0.0
    if capability not in {"ambiguous_capability", "product_help", "frontend_navigation"} and top_score - runner_up < 0.35:
        return "ambiguous_capability"
    return capability


def _build_dataset(results: list[dict[str, Any]], review_by_id: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    dataset = []
    for row in results:
        policy = row["result"]["capability_policy"]
        frame = row["result"]["semantic_frame"]
        review = review_by_id.get(str(row.get("id"))) or {}
        corrected = _capability(review.get("corrected_capability"))
        verdict = str(review.get("policy_verdict") or "")
        if corrected:
            label = corrected
            weight = 1.0
            source = "corrected_capability"
        elif verdict == "pass":
            label = _capability(policy.get("capability"))
            weight = 1.0
            source = "policy_pass"
        elif verdict == "partial":
            label = _capability(policy.get("capability"))
            weight = 0.35
            source = "policy_partial_weak"
        else:
            continue
        if not label:
            continue
        dataset.append({
            "id": row.get("id"),
            "group": row.get("group"),
            "question": row.get("question"),
            "label": label,
            "sample_weight": weight,
            "label_source": source,
            "current_capability": policy.get("capability"),
            "events": _feature_events(frame),
        })
    return dataset


def _accuracy(rows: list[dict[str, Any]], weights: dict[str, dict[str, float]]) -> dict[str, Any]:
    if not rows:
        return {"accuracy": 0.0, "macro_f1": 0.0, "count": 0, "by_group": {}}
    total_weight = sum(float(row["sample_weight"]) for row in rows)
    correct_weight = 0.0
    confusion: dict[str, Counter] = defaultdict(Counter)
    by_group: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        predicted = _predict(row["events"], weights)
        label = row["label"]
        sample_weight = float(row["sample_weight"])
        if predicted == label:
            correct_weight += sample_weight
        confusion[label][predicted] += sample_weight
        by_group[str(row.get("group"))].append(row)
    f1s = []
    for label in CAPABILITIES:
        tp = confusion[label][label]
        fp = sum(confusion[other][label] for other in CAPABILITIES if other != label)
        fn = sum(confusion[label][other] for other in CAPABILITIES if other != label)
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1s.append((2 * precision * recall / (precision + recall)) if precision + recall else 0.0)
    group_metrics = {}
    for group, group_rows in by_group.items():
        group_metrics[group] = _accuracy_shallow(group_rows, weights)
    return {
        "accuracy": round(correct_weight / total_weight if total_weight else 0.0, 4),
        "macro_f1": round(sum(f1s) / len(f1s), 4),
        "count": len(rows),
        "weighted_count": round(total_weight, 4),
        "by_group": group_metrics,
    }


def _accuracy_shallow(rows: list[dict[str, Any]], weights: dict[str, dict[str, float]]) -> dict[str, float]:
    total_weight = sum(float(row["sample_weight"]) for row in rows)
    correct_weight = 0.0
    for row in rows:
        if _predict(row["events"], weights) == row["label"]:
            correct_weight += float(row["sample_weight"])
    return {"accuracy": round(correct_weight / total_weight if total_weight else 0.0, 4), "count": len(rows)}


def _candidate_values(default: float) -> list[float]:
    values = {default, 0.0}
    for factor in (0.5, 0.75, 1.25, 1.5):
        values.add(default * factor)
    for delta in (-1.0, -0.5, 0.5, 1.0):
        values.add(default + delta)
    return sorted(round(max(-3.0, min(6.0, value)), 4) for value in values)


def _constrained(weights: dict[str, dict[str, float]]) -> tuple[dict[str, dict[str, float]], list[str]]:
    weights = copy.deepcopy(weights)
    reasons = []
    for feature, forced_capability in POLICY_HARD_CONSTRAINTS.items():
        caps = weights.setdefault(feature, {})
        max_other = max((value for cap, value in caps.items() if cap != forced_capability), default=0.0)
        if caps.get(forced_capability, 0.0) < max_other + 0.75:
            caps[forced_capability] = round(max_other + 0.75, 4)
            reasons.append(f"{feature}: raised {forced_capability} to preserve hard constraint")
    if weights.get("schema_fields", {}).get("database_query", 0.0) > 1.2:
        weights["schema_fields"]["database_query"] = 1.2
        reasons.append("schema_fields: capped database_query to avoid single-field overfit")
    if weights.get("values", {}).get("database_query", 0.0) > 1.6:
        weights["values"]["database_query"] = 1.6
        reasons.append("values: capped database_query to avoid enum-value overfit")
    if weights.get("negative_database_cue", {}).get("concept_answer", 0.0) < 2.5:
        weights.setdefault("negative_database_cue", {})["concept_answer"] = 2.5
        reasons.append("negative_database_cue: minimum concept_answer weight enforced")
    return weights, reasons


def _objective(rows: list[dict[str, Any]], weights: dict[str, dict[str, float]], default_weights: dict[str, dict[str, float]], l2: float) -> float:
    metrics = _accuracy(rows, weights)
    regularization = 0.0
    for feature, caps in weights.items():
        for capability, value in caps.items():
            regularization += (float(value) - float(default_weights.get(feature, {}).get(capability, 0.0))) ** 2
    return float(metrics["accuracy"]) + 0.25 * float(metrics["macro_f1"]) - l2 * regularization


def _calibrate(rows: list[dict[str, Any]], l2: float, rounds: int = 3) -> tuple[dict[str, dict[str, float]], list[dict[str, Any]]]:
    weights = copy.deepcopy(DEFAULT_POLICY_WEIGHTS)
    trace = []
    best_score = _objective(rows, weights, DEFAULT_POLICY_WEIGHTS, l2)
    features = sorted(weights.keys())
    for round_index in range(rounds):
        improved = False
        for feature in features:
            caps = sorted(weights.get(feature, {}).keys())
            for capability in caps:
                current = weights[feature][capability]
                best_value = current
                for value in _candidate_values(current):
                    trial = copy.deepcopy(weights)
                    trial[feature][capability] = value
                    trial, reasons = _constrained(trial)
                    score = _objective(rows, trial, DEFAULT_POLICY_WEIGHTS, l2)
                    if score > best_score + 0.0001:
                        best_score = score
                        best_value = trial[feature][capability]
                        best_trial = trial
                        trace.append({
                            "round": round_index + 1,
                            "feature": feature,
                            "capability": capability,
                            "old": current,
                            "new": best_value,
                            "objective": round(best_score, 6),
                            "constraint_notes": reasons,
                        })
                if best_value != current:
                    weights = best_trial
                    improved = True
        if not improved:
            break
    weights, reasons = _constrained(weights)
    if reasons:
        trace.append({"round": "final", "constraint_notes": reasons})
    return weights, trace


def _leave_one_group_out(rows: list[dict[str, Any]], l2: float) -> list[dict[str, Any]]:
    groups = sorted({str(row.get("group")) for row in rows})
    out = []
    for group in groups:
        train = [row for row in rows if row.get("group") != group]
        test = [row for row in rows if row.get("group") == group]
        weights, _trace = _calibrate(train, l2=l2, rounds=2)
        out.append({
            "held_out_group": group,
            "train": _accuracy(train, weights),
            "test": _accuracy(test, weights),
        })
    return out


def _weight_delta(default: dict[str, dict[str, float]], suggested: dict[str, dict[str, float]]) -> list[dict[str, Any]]:
    rows = []
    features = sorted(set(default) | set(suggested))
    for feature in features:
        caps = sorted(set(default.get(feature, {})) | set(suggested.get(feature, {})))
        for capability in caps:
            old = float(default.get(feature, {}).get(capability, 0.0))
            new = float(suggested.get(feature, {}).get(capability, 0.0))
            if not math.isclose(old, new, abs_tol=0.0001):
                rows.append({"feature": feature, "capability": capability, "old": round(old, 4), "new": round(new, 4), "delta": round(new - old, 4)})
    return rows


def _risk_cases(rows: list[dict[str, Any]], weights: dict[str, dict[str, float]]) -> list[dict[str, Any]]:
    risks = []
    for row in rows:
        predicted = _predict(row["events"], weights)
        if predicted != row["label"] or row.get("group") in HIGH_RISK_GROUPS:
            scores = _score(row["events"], weights)
            ordered = sorted(scores.items(), key=lambda item: (-item[1], item[0]))
            risks.append({
                "id": row["id"],
                "group": row["group"],
                "label": row["label"],
                "predicted": predicted,
                "current_capability": row["current_capability"],
                "margin": round(ordered[0][1] - ordered[1][1], 4) if len(ordered) > 1 else 0.0,
                "scores": scores,
                "label_source": row["label_source"],
            })
    return risks


def _write_report(path: Path, payload: dict[str, Any]) -> None:
    lines = [
        "# Semantic Policy Weight Calibration v9",
        "",
        f"Generated at: `{payload['generated_at']}`",
        "",
        "## Summary",
        "",
        f"- Training samples: `{payload['dataset']['sample_count']}`",
        f"- Weighted samples: `{payload['dataset']['weighted_count']}`",
        f"- Unsupported mapping: `unsupported -> ambiguous_capability`",
        f"- Default accuracy: `{payload['metrics']['default']['accuracy']}` macro-F1 `{payload['metrics']['default']['macro_f1']}`",
        f"- Suggested accuracy: `{payload['metrics']['suggested']['accuracy']}` macro-F1 `{payload['metrics']['suggested']['macro_f1']}`",
        f"- Calibration decision: `{payload['calibration_decision']['status']}`",
        "",
        "## Group Metrics",
        "",
        "| Group | Default Acc | Suggested Acc | Count |",
        "|---|---:|---:|---:|",
    ]
    default_groups = payload["metrics"]["default"]["by_group"]
    suggested_groups = payload["metrics"]["suggested"]["by_group"]
    for group in sorted(suggested_groups):
        lines.append(f"| {group} | {default_groups.get(group, {}).get('accuracy', 0.0)} | {suggested_groups[group]['accuracy']} | {suggested_groups[group]['count']} |")
    lines.extend(["", "## Leave-One-Group-Out", "", "| Held-out Group | Test Acc | Test Macro-F1 |", "|---|---:|---:|"])
    for item in payload["leave_one_group_out"]:
        lines.append(f"| {item['held_out_group']} | {item['test']['accuracy']} | {item['test']['macro_f1']} |")
    lines.extend(["", "## Weight Deltas", "", "| Feature | Capability | Old | New | Delta |", "|---|---|---:|---:|---:|"])
    for item in payload["weight_delta"]:
        lines.append(f"| {item['feature']} | {item['capability']} | {item['old']} | {item['new']} | {item['delta']} |")
    lines.extend(["", "## Rejected / Guarded Overfit Reasons", ""])
    notes = list(payload["constraint_notes"]) + list(payload["calibration_decision"].get("reasons") or [])
    if notes:
        for note in notes:
            lines.append(f"- {note}")
    else:
        lines.append("- No hard-constraint adjustments were required after calibration.")
    lines.extend(["", "## High-Risk / Mismatch Cases", "", "| ID | Group | Label | Suggested | Current | Margin | Source |", "|---|---|---|---|---|---:|---|"])
    for item in payload["risk_cases"][:80]:
        lines.append(f"| {item['id']} | {item['group']} | {item['label']} | {item['predicted']} | {item['current_capability']} | {item['margin']} | {item['label_source']} |")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Calibrate offline SemanticFrame CapabilityPolicy scoring weights.")
    parser.add_argument("--results", type=Path, default=DEFAULT_RESULTS)
    parser.add_argument("--review", type=Path, default=DEFAULT_REVIEW)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--l2", type=float, default=0.004)
    args = parser.parse_args()

    results_payload = _load_json(args.results)
    review_payload = _load_json(args.review)
    review_by_id = _review_map(review_payload)
    rows = _build_dataset(results_payload.get("results") or [], review_by_id)
    suggested, trace = _calibrate(rows, l2=args.l2)
    default_metrics = _accuracy(rows, DEFAULT_POLICY_WEIGHTS)
    suggested_metrics = _accuracy(rows, suggested)
    logo = _leave_one_group_out(rows, l2=args.l2)
    default_high_risk = {
        group: default_metrics["by_group"].get(group, {}).get("accuracy", 0.0)
        for group in HIGH_RISK_GROUPS
    }
    suggested_high_risk = {
        group: suggested_metrics["by_group"].get(group, {}).get("accuracy", 0.0)
        for group in HIGH_RISK_GROUPS
    }
    decision_reasons = []
    if not _weight_delta(DEFAULT_POLICY_WEIGHTS, suggested):
        decision_reasons.append("No coordinate-search candidate improved the regularized objective over the current hand-tuned weights.")
    if suggested_metrics["accuracy"] < default_metrics["accuracy"]:
        decision_reasons.append("Suggested weights were rejected because overall accuracy regressed.")
    if suggested_metrics["macro_f1"] < default_metrics["macro_f1"]:
        decision_reasons.append("Suggested weights were rejected because macro-F1 regressed.")
    for group in sorted(HIGH_RISK_GROUPS):
        if suggested_high_risk.get(group, 0.0) < default_high_risk.get(group, 0.0):
            decision_reasons.append(f"Suggested weights were rejected because high-risk group {group} regressed.")
    accepted = bool(_weight_delta(DEFAULT_POLICY_WEIGHTS, suggested)) and not any("rejected" in reason for reason in decision_reasons)
    constraint_notes = []
    for item in trace:
        constraint_notes.extend(item.get("constraint_notes") or [])
    payload = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "inputs": {
            "results": str(args.results),
            "review": str(args.review),
        },
        "dataset": {
            "sample_count": len(rows),
            "weighted_count": round(sum(float(row["sample_weight"]) for row in rows), 4),
            "label_counts": dict(Counter(row["label"] for row in rows)),
            "label_source_counts": dict(Counter(row["label_source"] for row in rows)),
        },
        "unsupported_mapping": {"unsupported": "ambiguous_capability"},
        "hard_constraints": dict(POLICY_HARD_CONSTRAINTS),
        "calibration_decision": {
            "status": "accepted" if accepted else "kept_default_weights",
            "reasons": decision_reasons,
            "high_risk_default_accuracy": default_high_risk,
            "high_risk_suggested_accuracy": suggested_high_risk,
        },
        "suggested_weights": suggested,
        "default_weights": DEFAULT_POLICY_WEIGHTS,
        "weight_delta": _weight_delta(DEFAULT_POLICY_WEIGHTS, suggested),
        "metrics": {
            "default": default_metrics,
            "suggested": suggested_metrics,
        },
        "leave_one_group_out": logo,
        "calibration_trace": trace,
        "constraint_notes": sorted(set(constraint_notes)),
        "risk_cases": _risk_cases(rows, suggested),
    }
    _write_json(args.output, payload)
    _write_report(args.report, payload)
    print(f"Semantic policy calibration -> {args.output}")
    print(f"Semantic policy calibration report -> {args.report}")
    print(f"Default accuracy={default_metrics['accuracy']} macro_f1={default_metrics['macro_f1']}")
    print(f"Suggested accuracy={suggested_metrics['accuracy']} macro_f1={suggested_metrics['macro_f1']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
