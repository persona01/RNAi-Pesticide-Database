import json
import os
import sys
from typing import Any, Dict, List


SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
BACKEND_DIR = os.path.dirname(SCRIPT_DIR)
sys.path.append(BACKEND_DIR)

from runtime_env import load_backend_env
try:
    from sse_client import stream_ai_chat
except ImportError:
    from scripts.sse_client import stream_ai_chat


CASES_PATH = os.path.join(SCRIPT_DIR, 'ai_acceptance_cases.json')


def load_cases() -> List[Dict[str, Any]]:
    with open(CASES_PATH, 'r', encoding='utf-8') as f:
        return json.load(f)


def contains_any(candidates: List[str], actual: str) -> bool:
    lowered_actual = (actual or '').lower()
    return any(candidate.lower() in lowered_actual for candidate in candidates)


def check_case(case: Dict[str, Any], base_url: str) -> Dict[str, Any]:
    messages = [{"role": "user", "content": case["question"]}]
    response = stream_ai_chat(messages, session_id=f"acceptance-{case['id']}", base_url=base_url)
    detected_intent = response.get("intent", "chat_qa")

    actual_mode = response.get("mode")
    actual_content = response.get("content", "") or ""
    actual_sql = response.get("sql_query", "") or ""
    route_intents = response.get("route_intents") or []

    failures = []

    if detected_intent != case.get("expected_intent"):
        failures.append(f"intent expected={case.get('expected_intent')} actual={detected_intent}")

    expected_mode = case.get("expected_mode")
    if expected_mode and actual_mode != expected_mode:
        failures.append(f"mode expected={expected_mode} actual={actual_mode}")

    expected_routes = case.get("expected_routes")
    if expected_routes:
        actual_routes = [item.get("route") for item in route_intents if isinstance(item, dict)]
        if not any(route in actual_routes for route in expected_routes):
            failures.append(f"routes expected one of {expected_routes} actual={actual_routes}")

    expected_column = case.get("expected_column")
    if expected_column:
        actual_columns = [item.get("column") for item in route_intents if isinstance(item, dict)]
        if expected_column not in actual_columns:
            failures.append(f"column expected={expected_column} actual={actual_columns}")

    expected_search_mode = case.get("expected_search_mode")
    if expected_search_mode:
        actual_search_modes = [item.get("search_mode") for item in route_intents if isinstance(item, dict)]
        if expected_search_mode not in actual_search_modes:
            failures.append(f"search_mode expected={expected_search_mode} actual={actual_search_modes}")

    expected_search_contains = case.get("expected_search_contains")
    if expected_search_contains:
        actual_search_values = " || ".join(
            [str(item.get("search", "")) for item in route_intents if isinstance(item, dict)]
        )
        if not contains_any(expected_search_contains, actual_search_values):
            failures.append(
                f"search expected to contain one of {expected_search_contains} actual={actual_search_values!r}"
            )

    sql_should_contain = case.get("sql_should_contain")
    if sql_should_contain:
        lowered_sql = actual_sql.lower()
        missing = [fragment for fragment in sql_should_contain if fragment.lower() not in lowered_sql]
        if missing:
            failures.append(f"sql missing fragments={missing} actual={actual_sql!r}")

    answer_should_contain = case.get("answer_should_contain")
    if answer_should_contain:
        missing = [fragment for fragment in answer_should_contain if fragment.lower() not in actual_content.lower()]
        if missing:
            failures.append(f"answer missing fragments={missing}")

    return {
        "id": case["id"],
        "question": case["question"],
        "detected_intent": detected_intent,
        "actual_mode": actual_mode,
        "pass": len(failures) == 0,
        "failures": failures,
        "route_intents": route_intents,
        "sql_query": actual_sql,
        "content_preview": actual_content[:200],
    }


def main() -> int:
    load_backend_env()
    if not os.environ.get('DEEPSEEK_API_KEY') and not os.environ.get('OPENAI_API_KEY'):
        print("Error: DEEPSEEK_API_KEY or OPENAI_API_KEY is required.")
        return 1

    base_url = os.environ.get("AI_BASE_URL", "http://localhost:5000")
    cases = load_cases()
    results = [check_case(case, base_url) for case in cases]

    passed = sum(1 for result in results if result["pass"])
    total = len(results)

    print(f"AI acceptance: {passed}/{total} passed\n")
    for result in results:
        status = "PASS" if result["pass"] else "FAIL"
        print(f"[{status}] {result['id']}")
        print(f"  Question: {result['question']}")
        print(f"  Intent: {result['detected_intent']}  Mode: {result['actual_mode']}")
        if result["failures"]:
            for failure in result["failures"]:
                print(f"  - {failure}")
        print()

    return 0 if passed == total else 2


if __name__ == "__main__":
    raise SystemExit(main())