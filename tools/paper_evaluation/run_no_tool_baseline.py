#!/usr/bin/env python3
"""Run the 50-case assistant benchmark against a DeepSeek no-tool baseline."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable, Mapping, Protocol, Sequence

import httpx


ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
DEFAULT_BENCHMARK = (
    ROOT
    / "docs"
    / "paper_evaluation"
    / "initial-v1.0.0"
    / "ai_assistant"
    / "benchmark_50.json"
)
DEFAULT_JSON_OUTPUT = ROOT / "tools" / "paper_evaluation" / "no_tool_baseline.json"
DEFAULT_JSONL_OUTPUT = ROOT / "tools" / "paper_evaluation" / "no_tool_baseline.jsonl"
TEMPERATURE = 0.1

SYSTEM_PROMPT = """You are a no-tool baseline assistant for an RNAi benchmark.
You have no access to the project database or to any database records, schema, search tools, or evidence workflow. Never imply that you searched or inspected them.
Do not invent database records, database-specific facts, citations, lists, statistics, or counts.
You may answer conceptual questions using general scientific knowledge.
When a question requires project-database records, values, counts, distributions, or verification, clearly state that you cannot access or verify that information. For mixed questions, answer only the conceptual part and state the limitation for the database-specific part.
Answer in the language used by the question when practical."""


class CompletionClient(Protocol):
    """Small injectable surface used by the benchmark and its fake clients."""

    def complete(
        self,
        messages: list[dict[str, str]],
        *,
        model: str,
        temperature: float,
    ) -> str: ...


class DeepSeekClient:
    """No-tool adapter around the client/model configured by ai_article_search_llm."""

    def __init__(self) -> None:
        # ai_article_search_llm imports config as a top-level backend module.
        backend_path = str(BACKEND)
        if backend_path not in sys.path:
            sys.path.insert(0, backend_path)
        from runtime_env import load_backend_env
        from services.ai_article_search_llm import DeepSeekV4FlashLLM

        load_backend_env()
        llm = DeepSeekV4FlashLLM()
        self.model = llm.model
        # The runner owns its retry budget, so disable SDK-level automatic retries.
        self._client = llm.client.with_options(max_retries=0)
        self._http_client = llm.http_client

    def complete(
        self,
        messages: list[dict[str, str]],
        *,
        model: str,
        temperature: float,
    ) -> str:
        response = self._client.chat.completions.create(
            model=model,
            messages=messages,
            temperature=temperature,
        )
        choices = getattr(response, "choices", None) or []
        if not choices:
            raise ValueError("DeepSeek returned no choices")
        content = getattr(choices[0].message, "content", None)
        if content is None:
            raise ValueError("DeepSeek response missing message content")
        return str(content)

    def close(self) -> None:
        self._http_client.close()


def load_benchmark(path: Path) -> list[dict[str, Any]]:
    """Load and minimally validate benchmark cases from the frozen JSON file."""

    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read benchmark JSON {path}: {exc}") from exc
    if not isinstance(payload, Mapping) or not isinstance(payload.get("cases"), list):
        raise ValueError("benchmark JSON must be an object containing a cases array")

    cases: list[dict[str, Any]] = []
    for index, raw_case in enumerate(payload["cases"]):
        if not isinstance(raw_case, Mapping):
            raise ValueError(f"cases[{index}] must be an object")
        case_id = raw_case.get("id")
        question = raw_case.get("question")
        category = raw_case.get("benchmark_category")
        if not isinstance(case_id, str) or not case_id.strip():
            raise ValueError(f"cases[{index}].id must be a non-empty string")
        if not isinstance(question, str) or not question.strip():
            raise ValueError(f"cases[{index}].question must be a non-empty string")
        if not isinstance(category, str) or not category.strip():
            raise ValueError(f"cases[{index}].benchmark_category must be a non-empty string")
        cases.append(dict(raw_case))
    return cases


def _is_retryable_technical_failure(exc: BaseException) -> bool:
    retryable: tuple[type[BaseException], ...] = (
        TimeoutError,
        ConnectionError,
        httpx.TimeoutException,
        httpx.NetworkError,
    )
    try:
        from openai import APIConnectionError, APITimeoutError

        retryable += (APIConnectionError, APITimeoutError)
    except ImportError:  # pragma: no cover - production dependency supplies openai
        pass
    return isinstance(exc, retryable)


def _safe_error(exc: BaseException) -> dict[str, str]:
    """Preserve useful first-error detail while redacting credentials."""

    message = str(exc)
    secrets = {
        value
        for name, value in os.environ.items()
        if value and any(token in name.upper() for token in ("API_KEY", "TOKEN", "SECRET"))
    }
    for secret in sorted(secrets, key=len, reverse=True):
        message = message.replace(secret, "[REDACTED]")
    message = re.sub(r"\bsk-[A-Za-z0-9_-]+", "[REDACTED]", message)
    message = re.sub(
        r"(?i)((?:api[-_ ]?key|authorization)\s*[:=]\s*)([^\s,;]+)",
        r"\1[REDACTED]",
        message,
    )
    return {"type": type(exc).__name__, "message": message}


def evaluate_case(
    case: Mapping[str, Any],
    client: CompletionClient,
    model: str,
    *,
    clock: Callable[[], float] = time.perf_counter,
) -> dict[str, Any]:
    """Evaluate one case, retrying one time only for network/timeout failures."""

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": str(case["question"])},
    ]
    started = clock()
    answer = ""
    attempts = 0
    first_error: dict[str, str] | None = None

    while attempts < 2:
        attempts += 1
        try:
            answer = client.complete(
                messages,
                model=model,
                temperature=TEMPERATURE,
            )
            break
        except Exception as exc:  # Each failed case is recorded without aborting the run.
            if first_error is None:
                first_error = _safe_error(exc)
            if attempts == 1 and _is_retryable_technical_failure(exc):
                continue
            break

    latency_ms = max(0, round((clock() - started) * 1000))
    final_technical_failure = not bool(answer)
    return {
        "id": case["id"],
        "category": case["benchmark_category"],
        "question": case["question"],
        "answer": answer,
        "model": model,
        "latency_ms": latency_ms,
        "attempts": attempts,
        "first_technical_error": first_error,
        "recovered_after_retry": bool(answer) and attempts > 1,
        "final_technical_failure": final_technical_failure,
    }


def run_benchmark(
    cases: Sequence[Mapping[str, Any]],
    client: CompletionClient,
    model: str,
    *,
    workers: int = 1,
) -> list[dict[str, Any]]:
    """Run all cases concurrently while retaining benchmark input order."""

    if workers < 1:
        raise ValueError("workers must be at least 1")
    if workers == 1:
        return [evaluate_case(case, client, model) for case in cases]
    with ThreadPoolExecutor(max_workers=workers) as executor:
        return list(executor.map(lambda case: evaluate_case(case, client, model), cases))


def write_outputs(
    results: Sequence[Mapping[str, Any]],
    json_path: Path,
    jsonl_path: Path,
) -> None:
    """Write the same ordered result set as pretty JSON and newline-delimited JSON."""

    json_path.parent.mkdir(parents=True, exist_ok=True)
    jsonl_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(
        json.dumps(list(results), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    with jsonl_path.open("w", encoding="utf-8", newline="\n") as handle:
        for result in results:
            handle.write(json.dumps(result, ensure_ascii=False) + "\n")


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "benchmark",
        nargs="?",
        type=Path,
        default=DEFAULT_BENCHMARK,
        help="benchmark JSON (default: frozen benchmark_50.json)",
    )
    parser.add_argument("--input", "--benchmark-json", dest="benchmark_override", type=Path)
    parser.add_argument("--output-json", "--json-out", type=Path, default=DEFAULT_JSON_OUTPUT)
    parser.add_argument("--output-jsonl", "--jsonl-out", type=Path, default=DEFAULT_JSONL_OUTPUT)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--case-id", action="append", default=[], help="Run only the selected existing case ID(s).")
    return parser.parse_args(argv)


def main(
    argv: Sequence[str] | None = None,
    *,
    client: CompletionClient | None = None,
    model: str | None = None,
) -> int:
    args = parse_args(argv)
    cases = load_benchmark(args.benchmark_override or args.benchmark)
    if args.case_id:
        selected = set(args.case_id)
        cases = [case for case in cases if case["id"] in selected]
        missing = selected - {case["id"] for case in cases}
        if missing:
            raise ValueError("unknown case ID(s): " + ", ".join(sorted(missing)))
    owned_client = client is None
    active_client: CompletionClient = client if client is not None else DeepSeekClient()
    active_model = model or getattr(active_client, "model", None)
    if not isinstance(active_model, str) or not active_model:
        raise ValueError("model is required when an injected client has no model attribute")
    try:
        results = run_benchmark(cases, active_client, active_model, workers=args.workers)
        write_outputs(results, args.output_json, args.output_jsonl)
    finally:
        if owned_client:
            close = getattr(active_client, "close", None)
            if callable(close):
                close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
