import json
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.paper_evaluation.direct_sql_baseline import (  # noqa: E402
    DirectSqlBaseline,
    SqlExecutionResult,
    SqlSafetyError,
    main,
    parse_query_plan,
    validate_sql,
)


SCHEMA = {
    "schema_version": 1,
    "database": "rnai_prod",
    "tables": {
        "sigs": {
            "columns": [
                {"name": "ID", "data_type": "integer"},
                {"name": "Target Pest", "data_type": "text"},
                {"name": "Target Gene", "data_type": "text"},
            ]
        },
        "higs": {
            "columns": [
                {"name": "ID", "data_type": "integer"},
                {"name": "Target Pest", "data_type": "text"},
                {"name": "Target Gene", "data_type": "text"},
            ]
        },
    },
}


class FakeLlm:
    model = "fake-deepseek"

    def __init__(self, plans, answers):
        self.plans = list(plans)
        self.answers = list(answers)
        self.calls = []

    def generate_plan(self, messages):
        self.calls.append(("plan", messages))
        return self.plans.pop(0)

    def generate_answer(self, messages):
        self.calls.append(("answer", messages))
        return self.answers.pop(0)


class FakeDb:
    def __init__(self):
        self.executed = []

    def load_schema(self):
        return SCHEMA | {"postgres_version": "PostgreSQL test", "schema_sha256": "schema-hash"}

    def execute_read_only(self, sql, parameters):
        self.executed.append((sql, list(parameters)))
        return SqlExecutionResult(
            columns=["count"],
            rows=[[7]],
            truncated=False,
            elapsed_ms=1.2,
        )


class DirectSqlBaselineTests(unittest.TestCase):
    def test_validate_sql_accepts_select_without_rewriting(self):
        sql = 'SELECT "Target Gene" FROM "sigs" WHERE "Target Pest" = %s'
        self.assertEqual(sql, validate_sql(sql, SCHEMA))

    def test_validate_sql_rejects_mutation_and_multiple_statements(self):
        with self.assertRaises(SqlSafetyError):
            validate_sql('DELETE FROM "sigs"', SCHEMA)
        with self.assertRaises(SqlSafetyError):
            validate_sql('SELECT 1; SELECT 2', SCHEMA)
        with self.assertRaises(SqlSafetyError):
            validate_sql('SELECT pg_sleep(10)', SCHEMA)

    def test_parse_query_plan_does_not_accept_project_metadata(self):
        parsed = parse_query_plan(
            {
                "mode": "database",
                "queries": [{"sql": 'SELECT 1', "parameters": []}],
            }
        )
        self.assertEqual("database", parsed["mode"])
        with self.assertRaises(ValueError):
            parse_query_plan(
                {
                    "mode": "database",
                    "queries": [],
                    "benchmark_category": "aggregation",
                }
            )

    def test_database_question_uses_direct_sql_and_only_question_metadata(self):
        llm = FakeLlm(
            [
                {
                    "mode": "database",
                    "queries": [
                        {
                            "sql": 'SELECT COUNT(*) AS count FROM "sigs"',
                            "parameters": [],
                        }
                    ],
                }
            ],
            ["There are 7 SIGS records."],
        )
        db = FakeDb()
        baseline = DirectSqlBaseline(llm, db, SCHEMA)

        result = baseline.answer("How many SIGS records are there?")

        self.assertEqual("There are 7 SIGS records.", result["answer"])
        self.assertEqual(
            [('SELECT COUNT(*) AS count FROM "sigs"', [])],
            db.executed,
        )
        plan_prompt = json.dumps(llm.calls[0][1], ensure_ascii=False)
        answer_prompt = json.dumps(llm.calls[1][1], ensure_ascii=False)
        self.assertIn("How many SIGS records are there?", plan_prompt)
        self.assertNotIn("case-9", plan_prompt + answer_prompt)
        self.assertNotIn("aggregation", plan_prompt + answer_prompt)
        self.assertNotIn("gold", plan_prompt + answer_prompt)
        answer_content = llm.calls[1][1][1]["content"]
        self.assertIn("SELECT COUNT(*) AS count", answer_content)
        self.assertIn("sigs", answer_content)
        self.assertIn('"rows": [[7]]', answer_content)

    def test_invalid_sql_is_recorded_without_replanning_or_execution(self):
        llm = FakeLlm(
            [{"mode": "database", "queries": [{"sql": 'DELETE FROM "sigs"', "parameters": []}]}],
            ["The query was not executed."],
        )
        db = FakeDb()
        result = DirectSqlBaseline(llm, db, SCHEMA).answer("Delete records.")

        self.assertEqual([], db.executed)
        self.assertEqual(2, len(llm.calls))
        self.assertEqual("The query was not executed.", result["answer"])
        self.assertEqual("sql_safety_error", result["queries"][0]["status"])

    def test_concept_mode_does_not_query_database(self):
        llm = FakeLlm(
            [{"mode": "concept", "answer": "RNA interference is gene silencing."}],
            [],
        )
        db = FakeDb()
        result = DirectSqlBaseline(llm, db, SCHEMA).answer("What is RNAi?")

        self.assertEqual("RNA interference is gene silencing.", result["answer"])
        self.assertEqual([], db.executed)
        self.assertEqual(1, len(llm.calls))

    def test_runner_writes_frozen_run_envelope_without_leaking_metadata(self):
        import tempfile

        llm = FakeLlm(
            [{"mode": "concept", "answer": "RNA interference is gene silencing."}],
            [],
        )
        db = FakeDb()
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory)
            benchmark = directory / "benchmark.json"
            output = directory / "run.json"
            output_jsonl = directory / "run.jsonl"
            benchmark.write_text(
                json.dumps(
                    {
                        "cases": [
                            {
                                "id": "case-9",
                                "benchmark_category": "concept",
                                "question": "What is RNAi?",
                                "gold": {"answer": "hidden"},
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            self.assertEqual(
                0,
                main(
                    [str(benchmark), "--output-json", str(output), "--output-jsonl", str(output_jsonl)],
                    client=llm,
                    database=db,
                ),
            )
            payload = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual("direct-sql-readonly-comparison-result-v1", payload["contract"])
            self.assertEqual("schema-hash", payload["schema_sha256"])
            self.assertNotIn("gold", json.dumps(payload, ensure_ascii=False))
            self.assertNotIn("gold", json.dumps(llm.calls, ensure_ascii=False))


if __name__ == "__main__":
    unittest.main()
