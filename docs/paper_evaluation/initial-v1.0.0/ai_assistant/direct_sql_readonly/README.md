# DeepSeek Direct-SQL Read-only Comparison Group

This directory documents the independent comparison group. It is not the V16
assistant path and must not import or call the V16 Planner, Compiler, ToolSpec,
Catalog, entity indexes, Judge, Composer, correction, or recovery workflow.

## Runtime path

```text
English user question + mechanically exported PostgreSQL schema
    -> DeepSeek generates original SQL
    -> read-only SQL safety boundary
    -> current PostgreSQL read-only connection executes that SQL unchanged
    -> DeepSeek receives the question, SQL, and raw result
    -> final answer
```

For a conceptual or out-of-scope question the first DeepSeek call may return a
direct answer and no database query is made. A database question uses one
planning/SQL-generation call, one PostgreSQL execution phase, and one answer
generation call. There is no automatic SQL repair, empty-result requery, or
LLM Judge.

## Input isolation

The model-facing baseline accepts only the question string and the schema
export. Benchmark ID, benchmark category, suite, gold/reference answer, and
case metadata remain outside the baseline interface and are added only to the
stored result record.

The schema is exported mechanically from PostgreSQL `information_schema` and
`pg_catalog`. No application entity index, alias cache, semantic catalog, or
question-specific few-shot example is injected.

## SQL boundary

The boundary:

- accepts only one `SELECT` or read-only `WITH` statement;
- rejects writes, DDL, multiple statements, dangerous functions, and tables
  outside the five public RNAi tables;
- uses parameter binding for model-provided values;
- opens a read-only transaction and checks the PostgreSQL query plan;
- never changes the generated SQL or adds a filter, table, field, join,
  aggregation, or retry;
- records raw columns, returned rows, truncation state, SQL hash, and errors.

The row limit is an output/transport limit. It is not inserted into the model's
SQL and must not be interpreted as the database total.

## Runner

The implementation is:

`tools/paper_evaluation/direct_sql_baseline.py`

Example after configuring the current PostgreSQL and DeepSeek environment:

```text
python tools/paper_evaluation/direct_sql_baseline.py \
  docs/paper_evaluation/initial-v1.0.0/ai_assistant/benchmark_50.json \
  --output-json docs/paper_evaluation/initial-v1.0.0/ai_assistant/direct_sql_readonly/run.json \
  --output-jsonl docs/paper_evaluation/initial-v1.0.0/ai_assistant/direct_sql_readonly/run.jsonl
```

The runner is serial by design. It performs one pass and does not retry model
or SQL failures. A later code change must use a new comparison version and
must not overwrite a frozen result.

## Result contract

The JSON output is an envelope with:

- `contract`: `direct-sql-readonly-comparison-result-v1`;
- PostgreSQL version, database name, schema hash, and access policy;
- each case's original question and stored benchmark metadata;
- the exact generated SQL, SQL SHA-256, bound parameters, raw result, and
  final DeepSeek answer.

The stored benchmark metadata is for offline grouping only; it is never sent
to either DeepSeek call.
