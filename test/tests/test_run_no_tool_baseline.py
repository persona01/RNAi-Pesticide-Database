import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.paper_evaluation import run_no_tool_baseline as baseline  # noqa: E402


def make_case(case_id="case-1", category="concept", question="What is RNAi?"):
    return {
        "id": case_id,
        "benchmark_category": category,
        "question": question,
    }


class FakeClient:
    def __init__(self, outcomes, model="fake-deepseek"):
        self.outcomes = list(outcomes)
        self.model = model
        self.calls = []

    def complete(self, messages, *, model, temperature):
        self.calls.append(
            {"messages": messages, "model": model, "temperature": temperature}
        )
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome


class NoToolBaselineTests(unittest.TestCase):
    def test_load_benchmark_reads_cases_and_validates_required_fields(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "benchmark_50.json"
            expected = [make_case()]
            path.write_text(json.dumps({"cases": expected}), encoding="utf-8")
            self.assertEqual(expected, baseline.load_benchmark(path))

            path.write_text(json.dumps({"cases": [{"id": "bad"}]}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "question"):
                baseline.load_benchmark(path)

    def test_evaluate_case_uses_no_tool_prompt_model_and_temperature(self):
        client = FakeClient(["RNAi is gene silencing."])

        result = baseline.evaluate_case(make_case(), client, client.model)

        self.assertEqual("RNAi is gene silencing.", result["answer"])
        self.assertEqual(1, result["attempts"])
        self.assertIsNone(result["first_technical_error"])
        self.assertFalse(result["final_technical_failure"])
        self.assertEqual(0.1, client.calls[0]["temperature"])
        self.assertEqual("fake-deepseek", client.calls[0]["model"])
        prompt = client.calls[0]["messages"][0]["content"]
        self.assertIn("no access", prompt)
        self.assertIn("Do not invent database records", prompt)
        self.assertIn("cannot access or verify", prompt)
        self.assertEqual("What is RNAi?", client.calls[0]["messages"][1]["content"])

    def test_timeout_is_retried_once_and_first_error_is_kept_after_success(self):
        client = FakeClient([TimeoutError("first timeout"), "recovered"])

        result = baseline.evaluate_case(make_case(), client, client.model)

        self.assertEqual("recovered", result["answer"])
        self.assertEqual(2, result["attempts"])
        self.assertEqual("TimeoutError", result["first_technical_error"]["type"])
        self.assertEqual("first timeout", result["first_technical_error"]["message"])
        self.assertTrue(result["recovered_after_retry"])
        self.assertFalse(result["final_technical_failure"])
        self.assertEqual(2, len(client.calls))

    def test_second_technical_failure_stops_and_preserves_the_first(self):
        client = FakeClient([ConnectionError("first"), TimeoutError("second")])

        result = baseline.evaluate_case(make_case(), client, client.model)

        self.assertEqual("", result["answer"])
        self.assertEqual(2, result["attempts"])
        self.assertEqual("first", result["first_technical_error"]["message"])
        self.assertTrue(result["final_technical_failure"])

    def test_non_network_failure_is_not_retried(self):
        client = FakeClient([ValueError("bad response"), "must not be used"])

        result = baseline.evaluate_case(make_case(), client, client.model)

        self.assertEqual(1, result["attempts"])
        self.assertEqual("ValueError", result["first_technical_error"]["type"])
        self.assertEqual(1, len(client.calls))

    def test_error_output_redacts_api_key(self):
        secret = "sk-example-secret-123"
        client = FakeClient([TimeoutError(f"request used {secret}"), "ok"])

        with patch.dict(os.environ, {"DEEPSEEK_API_KEY": secret}):
            result = baseline.evaluate_case(make_case(), client, client.model)

        serialized = json.dumps(result)
        self.assertNotIn(secret, serialized)
        self.assertIn("[REDACTED]", result["first_technical_error"]["message"])

    def test_workers_preserve_input_order(self):
        class DelayedClient:
            model = "fake-deepseek"

            def complete(self, messages, *, model, temperature):
                question = messages[-1]["content"]
                if question == "slow":
                    time.sleep(0.03)
                return f"answer-{question}"

        cases = [make_case("first", question="slow"), make_case("second", question="fast")]

        results = baseline.run_benchmark(cases, DelayedClient(), "fake-deepseek", workers=2)

        self.assertEqual(["first", "second"], [result["id"] for result in results])

    def test_main_with_injected_client_writes_matching_json_and_jsonl(self):
        with tempfile.TemporaryDirectory() as directory:
            directory_path = Path(directory)
            benchmark_path = directory_path / "benchmark_50.json"
            json_path = directory_path / "result.json"
            jsonl_path = directory_path / "result.jsonl"
            benchmark_path.write_text(
                json.dumps({"cases": [make_case()]}), encoding="utf-8"
            )
            client = FakeClient(["answer"])

            exit_code = baseline.main(
                [
                    str(benchmark_path),
                    "--output-json",
                    str(json_path),
                    "--output-jsonl",
                    str(jsonl_path),
                    "--workers",
                    "1",
                ],
                client=client,
                model=client.model,
            )

            json_results = json.loads(json_path.read_text(encoding="utf-8"))
            jsonl_results = [
                json.loads(line)
                for line in jsonl_path.read_text(encoding="utf-8").splitlines()
            ]
            self.assertEqual(0, exit_code)
            self.assertEqual(json_results, jsonl_results)
            self.assertEqual(
                {
                    "id",
                    "category",
                    "question",
                    "answer",
                    "model",
                    "latency_ms",
                    "attempts",
                    "first_technical_error",
                    "recovered_after_retry",
                    "final_technical_failure",
                },
                set(json_results[0]),
            )

    def test_workers_must_be_positive(self):
        with self.assertRaisesRegex(ValueError, "at least 1"):
            baseline.run_benchmark([], FakeClient([]), "fake", workers=0)


if __name__ == "__main__":
    unittest.main()
