from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

import requests


SCRIPT_DIR = Path(__file__).resolve().parent
BACKEND_DIR = SCRIPT_DIR.parent
ROOT_DIR = BACKEND_DIR.parent
QUERY_TEST_DIR = ROOT_DIR / "docs" / "query_test"
sys.path.append(str(BACKEND_DIR))

from runtime_env import load_backend_env  # noqa: E402

load_backend_env()

from config import DEEPSEEK_API_BASE, DEEPSEEK_API_KEY, DEEPSEEK_MODEL  # noqa: E402
from services.semantic_frame_policy import SemanticFramePolicyEvaluator  # noqa: E402


DEFAULT_CASES = QUERY_TEST_DIR / "semantic_frame_policy_probe_cases_v9.json"
DEFAULT_OUTPUT = QUERY_TEST_DIR / "semantic_frame_policy_probe_results_v9.json"
DEFAULT_REVIEW_OUTPUT = QUERY_TEST_DIR / "semantic_frame_policy_deepseek_review_v9.json"


def _load_cases(path: Path) -> list[dict[str, Any]]:
    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    if isinstance(data, list):
        return [dict(item) for item in data]
    if isinstance(data, dict) and "cases" in data:
        return [dict(item) for item in data["cases"]]
    raise ValueError(f"Case file must contain a JSON list or object with 'cases' key: {path}")


def _case_query(case: dict[str, Any]) -> str:
    return str(case.get("question") or case.get("query") or "")


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _strip_code_fence(text: str) -> str:
    text = str(text or "").strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].startswith("```"):
            lines = lines[:-1]
        return "\n".join(lines).strip()
    return text


def _deepseek_payload(batch: list[dict[str, Any]]) -> list[dict[str, str]]:
    compact_batch = []
    for item in batch:
        result = item["result"]
        frame = result["semantic_frame"]
        policy = result["capability_policy"]
        compact_batch.append({
            "id": item["id"],
            "question": item["question"],
            "focus_tags": item.get("focus_tags", []),
            "semantic_frame": {
                "fields": frame.get("fields", []),
                "entities": frame.get("entities", []),
                "values": frame.get("values", []),
                "requested_outputs": frame.get("requested_outputs", []),
                "operations": frame.get("operations", []),
                "relations": frame.get("relations", []),
                "negations": frame.get("negations", []),
                "ambiguity_flags": frame.get("ambiguity_flags", []),
            },
            "capability_policy": policy,
        })

    system = (
        "You are an independent reviewer for an RNAi database assistant intent layer. "
        "Review whether the proposed semantic_frame and capability_policy are accurate for each question. "
        "Do not assume focus_tags are expected labels; they are only coverage hints. "
        "Return JSON only."
    )
    user = {
        "instructions": [
            "For each case, judge semantic frame extraction accuracy and capability policy accuracy.",
            "Mark missing fields, wrong entities, wrong values, lost relations, lost negation, and policy mistakes.",
            "Use capability labels only when necessary: database_query, concept_answer, product_help, frontend_navigation, ambiguous_capability, unsupported.",
            "Return concise JSON with one review object per case.",
        ],
        "return_shape": {
            "reviews": [
                {
                    "id": "case id",
                    "frame_verdict": "pass|partial|fail",
                    "policy_verdict": "pass|partial|fail",
                    "corrected_capability": "label or null",
                    "missing_or_wrong_frame_items": ["short notes"],
                    "information_loss_risk": "low|medium|high",
                    "notes": "brief explanation"
                }
            ]
        },
        "cases": compact_batch,
    }
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": json.dumps(user, ensure_ascii=False)},
    ]


def _call_deepseek(batch: list[dict[str, Any]], timeout: int = 120) -> dict[str, Any]:
    if not DEEPSEEK_API_KEY:
        raise RuntimeError("DEEPSEEK_API_KEY or OPENAI_API_KEY is not configured.")
    response = requests.post(
        f"{DEEPSEEK_API_BASE.rstrip('/')}/chat/completions",
        headers={
            "Authorization": f"Bearer {DEEPSEEK_API_KEY}",
            "Content-Type": "application/json",
        },
        json={
            "model": DEEPSEEK_MODEL,
            "messages": _deepseek_payload(batch),
            "temperature": 0.0,
            "response_format": {"type": "json_object"},
        },
        timeout=timeout,
    )
    response.raise_for_status()
    content = response.json()["choices"][0]["message"]["content"]
    try:
        return json.loads(_strip_code_fence(content))
    except json.JSONDecodeError:
        return {"raw_content": content, "parse_error": "DeepSeek response was not valid JSON."}


def _batched(items: list[dict[str, Any]], size: int):
    for start in range(0, len(items), size):
        yield items[start:start + size]


def evaluate_cases(cases: list[dict[str, Any]], limit: int | None = None) -> list[dict[str, Any]]:
    evaluator = SemanticFramePolicyEvaluator()
    selected = cases[:limit] if limit else cases
    results: list[dict[str, Any]] = []
    for case in selected:
        question = _case_query(case)
        results.append({
            "id": case.get("id"),
            "group": case.get("group"),
            "question": question,
            "focus_tags": list(case.get("focus_tags") or []),
            "result": evaluator.evaluate(question),
        })
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate offline SemanticFrame + CapabilityPolicy probe cases.")
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--deepseek-output", type=Path, default=DEFAULT_REVIEW_OUTPUT)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--deepseek", action="store_true", help="Ask DeepSeek to review the extracted frames and policy decisions.")
    parser.add_argument("--batch-size", type=int, default=8)
    args = parser.parse_args()

    cases = _load_cases(args.cases)
    results = evaluate_cases(cases, args.limit)
    payload = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "case_file": str(args.cases),
        "case_count": len(results),
        "main_chain_integrated": False,
        "results": results,
    }
    _write_json(args.output, payload)
    print(f"Semantic frame policy results: {len(results)} cases -> {args.output}")

    if not args.deepseek:
        print("DeepSeek review skipped. Re-run with --deepseek to request independent review.")
        return 0

    reviews: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    for index, batch in enumerate(_batched(results, max(1, args.batch_size)), start=1):
        try:
            review = _call_deepseek(batch)
            reviews.append({"batch": index, "case_ids": [item["id"] for item in batch], "review": review})
            print(f"DeepSeek reviewed batch {index} ({len(batch)} cases).")
        except Exception as exc:
            errors.append({"batch": index, "case_ids": [item["id"] for item in batch], "error": str(exc)})
            print(f"DeepSeek review failed for batch {index}: {exc}")

    review_payload = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "source_results": str(args.output),
        "model": DEEPSEEK_MODEL,
        "batch_size": args.batch_size,
        "review_count": len(reviews),
        "error_count": len(errors),
        "reviews": reviews,
        "errors": errors,
    }
    _write_json(args.deepseek_output, review_payload)
    print(f"DeepSeek review output -> {args.deepseek_output}")
    return 0 if not errors else 2


if __name__ == "__main__":
    raise SystemExit(main())
