from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from runtime_env import load_backend_env  # noqa: E402

load_backend_env()

from services.evidence_workflow_v15 import EvidenceWorkflow  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the v15 evidence workflow independently.")
    parser.add_argument("question", nargs="*")
    parser.add_argument("--cases", type=Path, help="JSON file containing evidence smoke cases.")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    if args.cases:
        cases = json.loads(args.cases.read_text(encoding="utf-8"))
        results = []
        passed = 0
        workflow = EvidenceWorkflow()
        for case in cases:
            started = time.perf_counter()
            try:
                result = workflow.run(str(case["question"]), request_id=str(case.get("id") or ""))
            except Exception as exc:
                results.append(
                    {
                        "id": case.get("id"),
                        "question": case["question"],
                        "ok": False,
                        "checks": {
                            "terminal_exists": False,
                            "accepted_or_insufficient": False,
                            "composer_evidence_valid": False,
                            "error_evidence_not_cited": False,
                            "expected_terminal": False,
                        },
                        "elapsed_ms": round((time.perf_counter() - started) * 1000, 2),
                        "error": {"type": type(exc).__name__, "message": str(exc)},
                    }
                )
                continue
            accepted_content = [
                item.id for item in result.evidence
                if item.kind == "content_evidence" and item.id in set(result.judge.accepted_evidence_ids)
            ]
            error_ids = {
                item.id for item in result.evidence
                if item.kind in {"schema_error_evidence", "tool_error_evidence"}
            }
            checks = {
                "terminal_exists": result.terminal in {"answer", "insufficient", "clarification"},
                "accepted_or_insufficient": bool(accepted_content) or result.terminal in {"insufficient", "clarification"},
                "composer_evidence_valid": set(result.answer.used_evidence_ids).issubset(set(accepted_content)),
                "error_evidence_not_cited": not (set(result.answer.used_evidence_ids) & error_ids),
                "expected_terminal": result.terminal in set(case.get("allowed_terminals") or ["answer", "insufficient", "clarification"]),
            }
            ok = all(checks.values())
            passed += int(ok)
            results.append(
                {
                    "id": case.get("id"),
                    "question": case["question"],
                    "ok": ok,
                    "checks": checks,
                    "elapsed_ms": round((time.perf_counter() - started) * 1000, 2),
                    "result": result.model_dump(mode="json"),
                }
            )
        payload = {
            "contract": "evidence-v15-report",
            "case_count": len(results),
            "passed": passed,
            "failed": len(results) - passed,
            "results": results,
        }
    else:
        if not args.question:
            parser.error("provide a question or --cases")
        result = EvidenceWorkflow().run(" ".join(args.question))
        payload = result.model_dump(mode="json")
    text = json.dumps(payload, ensure_ascii=False, indent=2)
    if args.output:
        args.output.write_text(text + "\n", encoding="utf-8")
    print(text)
    if args.cases:
        return 0 if payload["failed"] == 0 else 1
    return 0 if result.terminal in {"answer", "insufficient", "clarification"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
