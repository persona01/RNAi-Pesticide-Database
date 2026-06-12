from __future__ import annotations

import argparse
import json
import platform
import sys
import time
from datetime import datetime, timezone
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from runtime_env import load_backend_env  # noqa: E402

load_backend_env()

from services.assistant_help import call_answer_llm  # noqa: E402
from services.v16 import SessionState, V16WorkflowError  # noqa: E402
from services.v16.workflow import RoutedV16Assistant  # noqa: E402


def concept_answer(question: str) -> str:
    return call_answer_llm(question, {"capability": "concept_answer", "database_used": False})


def report_failure(run_id, case, category, stage, actual, exception=None):
    failure = getattr(exception, "failure", None)
    return {
        "run_id": run_id,
        "case_id": case["id"],
        "question": case["question"],
        "failed_stage": stage,
        "expected": {"allowed_terminals": case["allowed_terminals"]},
        "actual": actual,
        "reproduction_input": case,
        "raw_stage_output": failure.raw_output if failure else {},
        "workflow_outputs": actual.get("result"),
        "accepted_evidence": actual.get("accepted_evidence", []),
        "rejected_evidence": actual.get("rejected_evidence", []),
        "reason_codes": actual.get("reason_codes", []),
        "round_trace": actual.get("round_trace", []),
        "stage_timings": actual.get("stage_timings", {}),
        "error_category": category,
        "impact_and_policy_violation": "Smoke acceptance failed; chain remained frozen.",
        "initial_hypotheses": [
            f"{stage} output violated strict v16 contract or policy.",
            "Catalog coverage or physical schema differs from requested business concepts.",
            "Evidence coverage was insufficient for requested answer.",
        ],
        "suggested_diagnostic_probes": [
            f"Replay raw {stage} output through corresponding Pydantic contract.",
            "Replay captured calls through Gate and fixed SQL executor.",
            "Compare accepted evidence with Composer claims and numeric values.",
        ],
        "exception": None if exception is None else {"type": type(exception).__name__, "message": str(exception)},
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Run eight real-environment v16 smoke cases.")
    parser.add_argument("--cases", type=Path, default=BACKEND_DIR.parent / "docs/query_test/ai_assistant_evidence_smoke_cases_v16.json")
    parser.add_argument("--output-dir", type=Path, default=BACKEND_DIR.parent / "docs/query_test")
    parser.add_argument("--case-id")
    args = parser.parse_args()

    run_id = datetime.now(timezone.utc).strftime("v16-smoke-%Y%m%dT%H%M%SZ")
    cases = json.loads(args.cases.read_text(encoding="utf-8"))
    if args.case_id:
        cases = [case for case in cases if case["id"] == args.case_id]
    assistant = RoutedV16Assistant(concept_answer=concept_answer)
    results, failures = [], []
    for case in cases:
        started = time.perf_counter()
        actual = {}
        try:
            routed = assistant.run(
                case["question"], request_id=case["id"],
                session_state=SessionState(session_id=f"smoke:{case['id']}"),
            )
            if isinstance(routed, dict) and routed.get("route") == "mixed":
                evidence_result = routed["evidence_part"]
                combined_answer = f"{routed.get('answer_part', '')}\n\n{evidence_result.answer.answer}".strip()
                accepted = set(evidence_result.judge.accepted_evidence_ids)
                cited = set(evidence_result.answer.used_evidence_ids)
                actual = {
                    "route": "mixed",
                    "answer": combined_answer,
                    "checks": {
                        "terminal_allowed": evidence_result.terminal in case["allowed_terminals"],
                        "concept_no_database": True,
                        "answer_nonempty": bool(combined_answer),
                        "citations_accepted": cited.issubset(accepted),
                    },
                    "result": evidence_result.model_dump(mode="json"),
                    "stage_timings": evidence_result.timings.model_dump(mode="json"),
                }
            elif isinstance(routed, dict):
                actual = {
                    "route": routed["route"], "answer": routed["answer"],
                    "checks": {
                        "terminal_allowed": "answer" in case["allowed_terminals"],
                        "concept_no_database": (
                            routed["route"] == "answer"
                            and routed.get("pipeline") == "v16_answer"
                            and routed.get("source_policy") == "model_knowledge"
                        ),
                        "answer_nonempty": bool(str(routed["answer"]).strip()),
                    },
                    "stage_timings": {"route_ms": routed["route_ms"]},
                }
            else:
                accepted = set(routed.judge.accepted_evidence_ids)
                rejected = [
                    item.model_dump(mode="json") for task in routed.judge.tasks for item in task.rejected_evidence
                ]
                cited = set(routed.answer.used_evidence_ids)
                physical_tokens = [
                    "Target Pest", "Target Gene", "Knockdown Efficiency", '"sigs"', '"higs"',
                ]
                checks = {
                    "terminal_allowed": routed.terminal in case["allowed_terminals"],
                    "citations_accepted": cited.issubset(accepted),
                    "no_error_evidence_cited": not cited.intersection(
                        item.id for item in routed.evidence if item.kind in {"tool_error_evidence", "gate_rejected_evidence"}
                    ),
                    "planner_schema_hidden": all(
                        token not in json.dumps(trace.planner_output, ensure_ascii=False)
                        for trace in routed.rounds for token in physical_tokens
                    ),
                }
                actual = {
                    "checks": checks,
                    "result": routed.model_dump(mode="json"),
                    "accepted_evidence": sorted(accepted),
                    "rejected_evidence": rejected,
                    "reason_codes": [item["reason_code"] for item in rejected],
                    "round_trace": [item.model_dump(mode="json") for item in routed.rounds],
                    "stage_timings": routed.timings.model_dump(mode="json"),
                }
            ok = all(actual["checks"].values())
            if not ok:
                failures.append(report_failure(
                    run_id, case, "test_expectation_failure", "acceptance", actual
                ))
        except V16WorkflowError as exc:
            category = f"{exc.failure.stage}_failure"
            actual = {"elapsed_ms": round((time.perf_counter() - started) * 1000, 2)}
            failures.append(report_failure(run_id, case, category, exc.failure.stage, actual, exc))
            ok = False
        except Exception as exc:
            actual = {"elapsed_ms": round((time.perf_counter() - started) * 1000, 2)}
            failures.append(report_failure(run_id, case, "infrastructure_failure", "infrastructure", actual, exc))
            ok = False
        results.append({
            "case_id": case["id"], "ok": ok,
            "elapsed_ms": round((time.perf_counter() - started) * 1000, 2),
            "actual": actual,
        })
        print(case["id"], flush=True)

    args.output_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "contract": "evidence-v16-real-llm-smoke",
        "run_id": run_id,
        "environment": {"python": sys.version, "platform": platform.platform()},
        "results": results,
        "passed": sum(item["ok"] for item in results),
        "failed": sum(not item["ok"] for item in results),
    }
    (args.output_dir / f"{run_id}.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    if failures:
        (args.output_dir / f"{run_id}-error-report.json").write_text(
            json.dumps({
                "run_id": run_id, "environment_and_config": payload["environment"],
                "failures": failures, "chain_modified_during_smoke": False,
            }, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
