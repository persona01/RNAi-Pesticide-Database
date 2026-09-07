"""Independent DeepSeek Direct-SQL read-only comparison group.

This module deliberately does not import the V16 planner, compiler, catalog,
entity indexes, judge, composer, or correction workflow.  The model receives
only the user's question and a mechanically exported PostgreSQL schema.  It
generates SQL directly; the database boundary validates and executes that SQL
without changing it; a second model call turns the raw result into an answer.
"""

from __future__ import annotations

import argparse
import datetime as _datetime
import hashlib
import json
import os
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Protocol, Sequence


ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))


DEFAULT_BENCHMARK = (
    ROOT
    / "docs"
    / "paper_evaluation"
    / "initial-v1.0.0"
    / "ai_assistant"
    / "benchmark_50.json"
)
DEFAULT_JSON_OUTPUT = ROOT / "tools" / "paper_evaluation" / "direct_sql_baseline.json"
DEFAULT_JSONL_OUTPUT = ROOT / "tools" / "paper_evaluation" / "direct_sql_baseline.jsonl"
DEFAULT_ALLOWED_TABLES = ("higs", "migs", "others", "sigs", "vigs")
DEFAULT_MAX_QUERIES = 2
DEFAULT_MAX_ROWS = 1000
DEFAULT_STATEMENT_TIMEOUT_MS = 15_000
TEMPERATURE = 0.1


class SqlSafetyError(ValueError):
    """The generated SQL violates the read-only comparison boundary."""


class DirectSqlClient(Protocol):
    model: str

    def generate_plan(self, messages: list[dict[str, str]]) -> Mapping[str, Any] | str: ...

    def generate_answer(self, messages: list[dict[str, str]]) -> str: ...


class DirectSqlDatabase(Protocol):
    def execute_read_only(self, sql: str, parameters: Sequence[Any]) -> "SqlExecutionResult": ...


@dataclass(frozen=True)
class SqlExecutionResult:
    columns: list[str]
    rows: list[list[Any]]
    truncated: bool
    elapsed_ms: float


def _json_safe(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if isinstance(value, Mapping):
        return {str(key): _json_safe(item) for key, item in value.items()}
    return str(value)


def _strip_sql_literals_and_comments(sql: str) -> str:
    """Replace literal/comment contents while retaining token boundaries."""

    output: list[str] = []
    index = 0
    state = "plain"
    while index < len(sql):
        char = sql[index]
        next_char = sql[index + 1] if index + 1 < len(sql) else ""
        if state == "plain":
            if char == "'":
                state = "single"
                output.append(" ")
            elif char == '"':
                state = "identifier"
                output.append(" ")
            elif char == "-" and next_char == "-":
                state = "line_comment"
                output.extend((" ", " "))
                index += 1
            elif char == "/" and next_char == "*":
                state = "block_comment"
                output.extend((" ", " "))
                index += 1
            else:
                output.append(char)
        elif state == "single":
            if char == "'":
                if next_char == "'":
                    output.extend((" ", " "))
                    index += 1
                else:
                    state = "plain"
                    output.append(" ")
            else:
                output.append(" ")
        elif state == "identifier":
            if char == '"':
                if next_char == '"':
                    output.extend((" ", " "))
                    index += 1
                else:
                    state = "plain"
                    output.append(" ")
            else:
                output.append(" ")
        elif state == "line_comment":
            if char in "\r\n":
                state = "plain"
                output.append(char)
            else:
                output.append(" ")
        else:  # block_comment
            if char == "*" and next_char == "/":
                state = "plain"
                output.extend((" ", " "))
                index += 1
            else:
                output.append(" ")
        index += 1
    if state in {"single", "identifier", "block_comment"}:
        raise SqlSafetyError("unterminated SQL literal or comment")
    return "".join(output)


def validate_sql(sql: str, schema: Mapping[str, Any]) -> str:
    """Validate SQL syntax class without rewriting the original SQL string."""

    if not isinstance(sql, str) or not sql.strip():
        raise SqlSafetyError("SQL must be a non-empty string")
    if len(sql) > 50_000:
        raise SqlSafetyError("SQL exceeds the maximum length")
    neutral = _strip_sql_literals_and_comments(sql)
    if ";" in neutral.rstrip().rstrip(";") or neutral.count(";") > 1:
        raise SqlSafetyError("multiple SQL statements are not allowed")
    if re.match(r"^\s*(SELECT|WITH)\b", neutral, flags=re.IGNORECASE) is None:
        raise SqlSafetyError("only SELECT or read-only WITH queries are allowed")
    forbidden = re.compile(
        r"\b(?:INSERT|UPDATE|DELETE|MERGE|UPSERT|DROP|ALTER|CREATE|TRUNCATE|GRANT|REVOKE|"
        r"COPY|CALL|DO|VACUUM|ANALYZE|LOCK|SET|RESET|PREPARE|EXECUTE|LISTEN|NOTIFY|"
        r"PG_SLEEP|PG_READ_FILE|PG_WRITE_FILE|PG_READ_BINARY_FILE|PG_LS_DIR|PG_STAT_FILE|"
        r"DBLINK|NEXTVAL|SETVAL|SET_CONFIG|CURRENT_SETTING|PG_ADVISORY_[A-Z_]*|LO_IMPORT|LO_EXPORT|"
        r"LO_UNLINK|PG_CATALOG|INFORMATION_SCHEMA|CURRENT_USER|SESSION_USER|CURRENT_DATABASE|"
        r"FOR\s+(?:UPDATE|NO\s+KEY\s+UPDATE|SHARE))\b",
        flags=re.IGNORECASE,
    )
    match = forbidden.search(neutral)
    if match:
        raise SqlSafetyError(f"forbidden SQL token: {match.group(0).upper()}")
    return sql


def _schema_table_names(schema: Mapping[str, Any]) -> set[str]:
    tables = schema.get("tables")
    if not isinstance(tables, Mapping):
        raise ValueError("schema must contain a tables object")
    return {str(name) for name in tables}


def parse_query_plan(payload: Mapping[str, Any] | str, *, max_queries: int = DEFAULT_MAX_QUERIES) -> dict[str, Any]:
    """Parse the tiny model contract and reject benchmark-specific metadata."""

    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except json.JSONDecodeError as exc:
            raise ValueError(f"DeepSeek query plan is not valid JSON: {exc}") from exc
    if not isinstance(payload, Mapping):
        raise ValueError("DeepSeek query plan must be a JSON object")
    allowed = {"mode", "queries", "answer"}
    unexpected = set(payload) - allowed
    if unexpected:
        raise ValueError("query plan contains unsupported fields: " + ", ".join(sorted(map(str, unexpected))))
    mode = payload.get("mode")
    if mode not in {"database", "concept", "out_of_scope"}:
        raise ValueError("query plan mode must be database, concept, or out_of_scope")
    if mode != "database":
        answer = payload.get("answer")
        if not isinstance(answer, str) or not answer.strip():
            raise ValueError("non-database query plans require an answer")
        return {"mode": mode, "queries": [], "answer": answer}
    queries = payload.get("queries")
    if not isinstance(queries, list) or not queries:
        raise ValueError("database query plan requires at least one query")
    if len(queries) > max_queries:
        raise ValueError(f"database query plan contains more than {max_queries} queries")
    normalized: list[dict[str, Any]] = []
    for index, query in enumerate(queries):
        if not isinstance(query, Mapping):
            raise ValueError(f"queries[{index}] must be an object")
        if set(query) - {"sql", "parameters"}:
            raise ValueError(f"queries[{index}] contains unsupported fields")
        sql = query.get("sql")
        parameters = query.get("parameters", [])
        if not isinstance(sql, str) or not sql.strip():
            raise ValueError(f"queries[{index}].sql must be a non-empty string")
        if not isinstance(parameters, list):
            raise ValueError(f"queries[{index}].parameters must be an array")
        if any(isinstance(value, (dict, list, tuple)) for value in parameters):
            raise ValueError(f"queries[{index}].parameters must contain scalar values")
        normalized.append({"sql": sql, "parameters": list(parameters)})
    return {"mode": "database", "queries": normalized}


def _dump(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, default=_json_safe)


def build_plan_messages(question: str, schema: Mapping[str, Any]) -> list[dict[str, str]]:
    if not isinstance(question, str) or not question.strip():
        raise ValueError("question must be a non-empty string")
    system = (
        "You are an independent PostgreSQL text-to-SQL baseline. "
        "You are not part of an application planner, entity index, catalog, judge, composer, or correction workflow. "
        "Use only the mechanically exported PostgreSQL schema supplied below. "
        "Return one JSON object and no markdown. For database questions, generate the original SQL directly. "
        "Use PostgreSQL identifiers exactly as shown and parameter placeholders (%s) for user values. "
        "The execution driver uses psycopg parameter syntax: put wildcard characters in a parameter value "
        "and use ILIKE %s, or escape a literal percent as %%; never place a single percent literal next to %s. "
        "When using UNION or UNION ALL, every branch must select the same number and order of columns; "
        "prefer a small explicit common column set instead of SELECT *. "
        "Use at most two SELECT queries. Never invent aliases, records, values, or tables. "
        "For conceptual or unsupported questions, return mode concept or out_of_scope and a concise answer. "
        "Do not include benchmark IDs, categories, reference answers, or project-internal fields. "
        "The allowed JSON contract is: database => {mode, queries:[{sql,parameters}]}; "
        "concept/out_of_scope => {mode, answer}."
    )
    user = "PostgreSQL schema:\n" + _dump(schema) + "\n\nUser question:\n" + question
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def build_answer_messages(
    question: str,
    queries: Sequence[Mapping[str, Any]],
) -> list[dict[str, str]]:
    system = (
        "Answer the user's question using only the supplied PostgreSQL query text and raw results. "
        "Do not claim that you searched anything beyond these results. "
        "Do not invent missing values. Distinguish returned examples from totals when truncated is true. "
        "If a query failed or the result is insufficient, state that plainly. "
        "Answer directly in the language of the user question."
    )
    user = "User question:\n" + question + "\n\nExecuted queries and raw results:\n" + _dump(list(queries))
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


class DirectSqlBaseline:
    def __init__(
        self,
        client: DirectSqlClient,
        database: DirectSqlDatabase,
        schema: Mapping[str, Any],
        *,
        max_queries: int = DEFAULT_MAX_QUERIES,
    ) -> None:
        self.client = client
        self.database = database
        self.schema = dict(schema)
        self.max_queries = max_queries

    def answer(self, question: str) -> dict[str, Any]:
        if not isinstance(question, str) or not question.strip():
            raise ValueError("question must be a non-empty string")
        started = time.perf_counter()
        result: dict[str, Any] = {
            "question": question,
            "model": getattr(self.client, "model", None),
            "answer": "",
            "mode": None,
            "queries": [],
            "llm_calls": 0,
            "technical_error": None,
        }
        try:
            plan_payload = self.client.generate_plan(build_plan_messages(question, self.schema))
            result["llm_calls"] = 1
            plan = parse_query_plan(plan_payload, max_queries=self.max_queries)
            result["mode"] = plan["mode"]
        except Exception as exc:
            result["technical_error"] = _safe_error(exc)
            result["latency_ms"] = _elapsed_ms(started)
            return result

        if plan["mode"] != "database":
            result["answer"] = plan["answer"]
            result["latency_ms"] = _elapsed_ms(started)
            return result

        query_records: list[dict[str, Any]] = []
        for query in plan["queries"]:
            sql = query["sql"]
            parameters = query["parameters"]
            record: dict[str, Any] = {
                "sql": sql,
                "sql_sha256": hashlib.sha256(sql.encode("utf-8")).hexdigest(),
                "parameters": parameters,
                "status": "not_executed",
            }
            try:
                validate_sql(sql, self.schema)
                execution = self.database.execute_read_only(sql, parameters)
            except SqlSafetyError as exc:
                record["status"] = "sql_safety_error"
                record["error"] = _safe_error(exc)
            except Exception as exc:
                record["status"] = "database_error"
                record["error"] = _safe_error(exc)
            else:
                record.update(
                    {
                        "status": "ok",
                        "columns": execution.columns,
                        "rows": _json_safe(execution.rows),
                        "truncated": execution.truncated,
                        "elapsed_ms": execution.elapsed_ms,
                    }
                )
            query_records.append(record)
        result["queries"] = query_records

        try:
            result["answer"] = self.client.generate_answer(build_answer_messages(question, query_records))
            result["llm_calls"] = 2
        except Exception as exc:
            result["technical_error"] = _safe_error(exc)
        result["latency_ms"] = _elapsed_ms(started)
        return result


def evaluate_case(baseline: DirectSqlBaseline, case: Mapping[str, Any]) -> dict[str, Any]:
    """Keep benchmark metadata outside the model-facing baseline interface."""

    result = baseline.answer(str(case["question"]))
    result["id"] = case.get("id")
    result["category"] = case.get("benchmark_category")
    return result


def _elapsed_ms(started: float) -> int:
    return max(0, round((time.perf_counter() - started) * 1000))


def _safe_error(exc: BaseException) -> dict[str, str]:
    message = str(exc)
    for key, value in os.environ.items():
        if value and any(token in key.upper() for token in ("API_KEY", "TOKEN", "SECRET", "PASSWORD")):
            message = message.replace(value, "[REDACTED]")
    message = re.sub(r"\bsk-[A-Za-z0-9_-]+", "[REDACTED]", message)
    return {"type": type(exc).__name__, "message": message[:500]}


class DeepSeekDirectSqlClient:
    """One-call-at-a-time DeepSeek adapter with no automatic retries."""

    def __init__(self, *, timeout_seconds: int = 90) -> None:
        from runtime_env import get_llm_runtime_settings, load_backend_env

        load_backend_env()
        settings = get_llm_runtime_settings()
        self.api_key = str(settings["api_key"] or "")
        self.base_url = str(settings["base_url"] or "")
        self.model = str(settings["model"] or "")
        self.timeout_seconds = timeout_seconds
        if not self.api_key:
            raise RuntimeError("DEEPSEEK_API_KEY is not configured")

    def _complete(self, messages: list[dict[str, str]], *, json_mode: bool) -> str:
        from services.deepseek_http_client import post_chat_completions

        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": TEMPERATURE,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        response = post_chat_completions(self.base_url, self.api_key, payload, self.timeout_seconds)
        response.raise_for_status()
        choices = response.json().get("choices") or []
        if not choices:
            raise ValueError("DeepSeek returned no choices")
        content = choices[0].get("message", {}).get("content")
        if not isinstance(content, str) or not content.strip():
            raise ValueError("DeepSeek returned empty content")
        return content

    def generate_plan(self, messages: list[dict[str, str]]) -> Mapping[str, Any]:
        return json.loads(self._complete(messages, json_mode=True))

    def generate_answer(self, messages: list[dict[str, str]]) -> str:
        return self._complete(messages, json_mode=False)


class PostgresDirectSqlDatabase:
    """A PostgreSQL-native read-only boundary for the comparison group."""

    def __init__(
        self,
        *,
        dsn: str | None = None,
        allowed_tables: Sequence[str] = DEFAULT_ALLOWED_TABLES,
        max_rows: int = DEFAULT_MAX_ROWS,
        statement_timeout_ms: int = DEFAULT_STATEMENT_TIMEOUT_MS,
    ) -> None:
        self.dsn = dsn
        self.allowed_tables = tuple(sorted(set(allowed_tables)))
        self.max_rows = max_rows
        self.statement_timeout_ms = statement_timeout_ms
        self._connection = None

    def _connect(self):
        import psycopg
        from psycopg.rows import dict_row

        if self._connection is None or self._connection.closed:
            from runtime_env import load_backend_env

            load_backend_env()
            if self.dsn:
                conninfo = self.dsn
            else:
                from config import POSTGRES_DSN, POSTGRES_DB, POSTGRES_HOST, POSTGRES_PASSWORD, POSTGRES_PORT, POSTGRES_USER

                conninfo = POSTGRES_DSN or (
                    f"dbname={POSTGRES_DB} user={POSTGRES_USER} password={POSTGRES_PASSWORD} "
                    f"host={POSTGRES_HOST} port={POSTGRES_PORT}"
                )
            self._connection = psycopg.connect(conninfo, row_factory=dict_row)
        return self._connection

    def load_schema(self) -> dict[str, Any]:
        conn = self._connect()
        placeholders = list(self.allowed_tables)
        with conn.cursor() as cursor:
            cursor.execute("BEGIN")
            cursor.execute("SET TRANSACTION READ ONLY")
            cursor.execute(
                """
                SELECT c.table_name, c.column_name, c.data_type, c.udt_name,
                       c.is_nullable, c.column_default, d.description AS comment
                FROM information_schema.columns c
                JOIN pg_catalog.pg_class pc
                  ON pc.relname = c.table_name
                JOIN pg_catalog.pg_namespace pn
                  ON pn.oid = pc.relnamespace AND pn.nspname = c.table_schema
                JOIN pg_catalog.pg_attribute pa
                  ON pa.attrelid = pc.oid AND pa.attname = c.column_name
                LEFT JOIN pg_catalog.pg_description d
                  ON d.objoid = pc.oid AND d.objsubid = pa.attnum
                WHERE c.table_schema = 'public' AND c.table_name = ANY(%s)
                ORDER BY c.table_name, c.ordinal_position
                """,
                (placeholders,),
            )
            columns = cursor.fetchall()
            cursor.execute(
                """
                SELECT tc.table_name, kcu.column_name, tc.constraint_type,
                       ccu.table_name AS foreign_table_name,
                       ccu.column_name AS foreign_column_name
                FROM information_schema.table_constraints tc
                JOIN information_schema.key_column_usage kcu
                  ON tc.constraint_name = kcu.constraint_name
                 AND tc.table_schema = kcu.table_schema
                LEFT JOIN information_schema.constraint_column_usage ccu
                  ON tc.constraint_name = ccu.constraint_name
                 AND tc.table_schema = ccu.table_schema
                WHERE tc.table_schema = 'public' AND tc.table_name = ANY(%s)
                ORDER BY tc.table_name, kcu.column_name
                """,
                (placeholders,),
            )
            constraints = cursor.fetchall()
            cursor.execute("SELECT current_database() AS database, version() AS version")
            source = cursor.fetchone()
            conn.rollback()

        tables: dict[str, dict[str, Any]] = {}
        for row in columns:
            table = row["table_name"]
            tables.setdefault(table, {"columns": [], "constraints": []})["columns"].append(
                {
                    "name": row["column_name"],
                    "data_type": row["data_type"],
                    "udt_name": row["udt_name"],
                    "nullable": row["is_nullable"] == "YES",
                    "default": row["column_default"],
                    "comment": row["comment"],
                }
            )
        for row in constraints:
            table = row["table_name"]
            if table not in tables:
                continue
            tables[table]["constraints"].append(
                {
                    "type": row["constraint_type"],
                    "column": row["column_name"],
                    "foreign_table": row["foreign_table_name"],
                    "foreign_column": row["foreign_column_name"],
                }
            )
        schema = {
            "schema_version": 1,
            "database": source["database"] if source else None,
            "tables": {name: tables[name] for name in sorted(tables)},
        }
        canonical = json.dumps(schema, ensure_ascii=False, sort_keys=True, default=_json_safe).encode("utf-8")
        schema["schema_sha256"] = hashlib.sha256(canonical).hexdigest()
        schema["postgres_version"] = source["version"] if source else None
        return schema

    def _validate_plan_relations(self, cursor, sql: str, parameters: Sequence[Any]) -> None:
        cursor.execute("EXPLAIN (FORMAT JSON) " + sql, tuple(parameters))
        payload = cursor.fetchone()
        plan = payload["QUERY PLAN"] if isinstance(payload, Mapping) else payload[0]

        def walk(node: Any):
            if isinstance(node, Mapping):
                if "Relation Name" in node:
                    schema = node.get("Schema") or "public"
                    if schema != "public" or node["Relation Name"] not in self.allowed_tables:
                        raise SqlSafetyError("SQL references a table outside the direct-SQL allowlist")
                for value in node.values():
                    yield from walk(value)
            elif isinstance(node, list):
                for value in node:
                    yield from walk(value)

        list(walk(plan))

    def execute_read_only(self, sql: str, parameters: Sequence[Any]) -> SqlExecutionResult:
        validate_sql(sql, {"tables": {name: {} for name in self.allowed_tables}})
        conn = self._connect()
        started = time.perf_counter()
        try:
            from psycopg.rows import tuple_row

            # Schema extraction uses dict rows; user SQL must preserve the
            # database's raw positional values instead of iterating dict keys.
            with conn.cursor(row_factory=tuple_row) as cursor:
                cursor.execute("BEGIN")
                cursor.execute("SET TRANSACTION READ ONLY")
                # PostgreSQL does not accept a bind parameter in SET LOCAL.
                # This value is an internal, validated integer—not model SQL.
                cursor.execute(f"SET LOCAL statement_timeout = {int(self.statement_timeout_ms)}")
                self._validate_plan_relations(cursor, sql, parameters)
                cursor.execute(sql, tuple(parameters))
                columns = [item.name for item in (cursor.description or [])]
                raw_rows = cursor.fetchmany(self.max_rows + 1)
                truncated = len(raw_rows) > self.max_rows
                rows = [[_json_safe(value) for value in row] for row in raw_rows[: self.max_rows]]
                conn.rollback()
                return SqlExecutionResult(columns, rows, truncated, _elapsed_ms(started))
        except Exception:
            conn.rollback()
            raise

    def close(self) -> None:
        if self._connection is not None:
            self._connection.close()
            self._connection = None


def load_benchmark(path: Path) -> list[dict[str, Any]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, Mapping) or not isinstance(payload.get("cases"), list):
        raise ValueError("benchmark JSON must contain a cases array")
    cases = []
    for index, raw in enumerate(payload["cases"]):
        if not isinstance(raw, Mapping):
            raise ValueError(f"cases[{index}] must be an object")
        if not isinstance(raw.get("id"), str) or not raw["id"].strip():
            raise ValueError(f"cases[{index}].id must be a non-empty string")
        if not isinstance(raw.get("question"), str) or not raw["question"].strip():
            raise ValueError(f"cases[{index}].question must be a non-empty string")
        cases.append(dict(raw))
    return cases


def build_run_metadata(schema: Mapping[str, Any], *, max_rows: int) -> dict[str, Any]:
    return {
        "contract": "direct-sql-readonly-comparison-result-v1",
        "comparison_group": "deepseek_direct_sql_readonly",
        "generated_at": _datetime.datetime.now(_datetime.timezone.utc).isoformat(),
        "database": schema.get("database"),
        "postgres_version": schema.get("postgres_version"),
        "schema_sha256": schema.get("schema_sha256"),
        "access_policy": {
            "read_only": True,
            "allowed_statement": "SELECT",
            "allow_with_select": True,
            "allow_multiple_statements": False,
            "max_rows": max_rows,
            "sql_rewrite": False,
            "automatic_replanning": False,
        },
    }


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("benchmark", nargs="?", type=Path, default=DEFAULT_BENCHMARK)
    parser.add_argument("--output-json", type=Path, default=DEFAULT_JSON_OUTPUT)
    parser.add_argument("--output-jsonl", type=Path, default=DEFAULT_JSONL_OUTPUT)
    parser.add_argument("--case-id", action="append", default=[])
    parser.add_argument("--max-rows", type=int, default=DEFAULT_MAX_ROWS)
    parser.add_argument("--postgres-dsn", default=None)
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None, *, client: DirectSqlClient | None = None, database: PostgresDirectSqlDatabase | None = None) -> int:
    args = parse_args(argv)
    cases = load_benchmark(args.benchmark)
    if args.case_id:
        selected = set(args.case_id)
        cases = [case for case in cases if case["id"] in selected]
        missing = selected - {case["id"] for case in cases}
        if missing:
            raise ValueError("unknown case ID(s): " + ", ".join(sorted(missing)))
    owned_client = client is None
    owned_database = database is None
    active_client = client or DeepSeekDirectSqlClient()
    active_database = database or PostgresDirectSqlDatabase(dsn=args.postgres_dsn, max_rows=args.max_rows)
    try:
        schema = active_database.load_schema()
        baseline = DirectSqlBaseline(active_client, active_database, schema)
        results = [evaluate_case(baseline, case) for case in cases]
        metadata = build_run_metadata(schema, max_rows=args.max_rows)
        payload = {**metadata, "results": results}
        args.output_json.parent.mkdir(parents=True, exist_ok=True)
        args.output_jsonl.parent.mkdir(parents=True, exist_ok=True)
        args.output_json.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2, default=_json_safe) + "\n",
            encoding="utf-8",
        )
        with args.output_jsonl.open("w", encoding="utf-8", newline="\n") as handle:
            for result in results:
                handle.write(json.dumps({**metadata, "result": result}, ensure_ascii=False, default=_json_safe) + "\n")
    finally:
        if owned_database:
            active_database.close()
        if owned_client:
            close = getattr(active_client, "close", None)
            if callable(close):
                close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
