# RNAi Backend Final Architecture And Migration Plan

Status: calibrated through the `grill-me` architecture review on 2026-05-26.

This document replaces the earlier working status note. It is the implementation plan for restoring, migrating, verifying, deploying, and then cleaning the backend. The existing file name is retained as `docs/status-edditing.md`.

## 1. Confirmed Decisions

| Topic | Decision |
| --- | --- |
| Online source of truth | PostgreSQL database `rnai_prod` only |
| SQLite scope | Migrate all data needed from `backend/rnai.db`; do not keep SQLite as an online read source after validation |
| Mutable state | Store all mutable business state in PostgreSQL |
| Preserved extraction chain | `downstream_reference` only |
| Removed extraction chain | Legacy `articleanalysis` / old AI reader pipeline |
| `downstream_reference` state | Move submissions, records, and logs from SQLite to PostgreSQL |
| Entity normalization cache | Replace `entity_normalization_cache.json` with PostgreSQL tables for latest state and historical hits |
| Static mapping registry | Keep `backend/config/schema_registry.json` as a single, manually maintained, Git-reviewed file |
| `schema_registry.json` role | Field-to-column import mapping only; not an online semantic retrieval store |
| Default production runtime | CPU deployment; no mandatory NVIDIA Container Toolkit or CUDA image |
| Verification scope | All externally exposed backend APIs, with full success-path coverage for core APIs |
| Cleanup safety | No deletion before migration validation and a source-only Git checkpoint; runtime data and secrets are backed up separately |

## 2. Current Findings That Drive This Plan

| Severity | File | Current finding | Required outcome |
| --- | --- | --- | --- |
| P0 | `backend/scripts/migrate_rnai_sqlite_to_postgres.py` | Drops and recreates tables; migrates a fixed subset; does not rebuild the complete production schema, constraints, or indexes | Replace with controlled migration/schema workflow before production migration |
| P0 | `backend/api/data_routes.py` | Current working-tree import was previously found inconsistent with `database.py` for `get_table_columns` | Fix import boundary and prove clean rebuild imports the application |
| P0 | `backend/api/ai_routes.py` | `/api/sql/execute` defaults enabled and exposes raw read SQL without an auth boundary | Disable by default or protect with authorization and limits before deployment |
| P0 | `backend/.env` | Runtime values previously inspected as empty for API key, Flask secret, and PostgreSQL password | Deployment must fail fast on empty required secrets |
| P1 | `backend/backend_operator/downstream_reference_db.py` | Uses SQLite WAL for active task state | Replace with PostgreSQL repository implementation |
| P1 | `backend/error_reports/ai_reader/*.json` | Existing downstream reports show `sqlite3.OperationalError: database is locked` | Eliminate SQLite queue contention through PostgreSQL migration |
| P1 | `backend/config/supervisord.conf` | Still starts `articleanalysis-worker` | Remove legacy worker from target deployment |
| P1 | `backend/Dockerfile`, `backend/docker-compose.yml` | Default deployment requires CUDA/NVIDIA despite retained code calling external DeepSeek API | Convert main deployment path to CPU |
| P1 | `backend/entity_normalization_cache.json` | Read as cache by Hybrid Retriever; contains mojibake and has no current writer | Migrate clean records to PostgreSQL and remove file read path |
| P2 | `backend/api/export_routes.py` | Visible mojibake in docstrings | Normalize UTF-8 text while repairing active code |

## 3. Target Runtime Architecture

```text
Frontend
  -> Flask API
     -> Auth / Data / Search / Stats / Sequence / Export
     -> Hybrid RAG: Retriever -> Planner -> Validator -> Executor -> Synthesizer
     -> downstream_reference API -> PostgreSQL task queue
                                  -> downstream_reference worker
                                  -> DeepSeek API + PDF parser
  -> PostgreSQL rnai_prod
     -> main RNAi tables
     -> auth tables
     -> downstream_reference tables
     -> entity normalization tables
  -> Persistent filesystem volumes
     -> uploaded PDFs
     -> non-sensitive diagnostic error reports
```

The application must not depend on a runtime `.db`, `.db-wal`, `.db-shm`, or writable JSON cache file.

## 4. PostgreSQL Data Model Changes

### 4.1 Main RNAi And Auth Data

Migrate all source tables required by the application from `backend/rnai.db`, including the currently identified tables:

| Source table | Target | Validation |
| --- | --- | --- |
| `sigs` | PostgreSQL table `sigs` | Row count, boundary samples, indexes, constraints |
| `higs` | PostgreSQL table `higs` | Row count, boundary samples, indexes, constraints |
| `migs` | PostgreSQL table `migs` | Row count, boundary samples, indexes, constraints |
| `vigs` | PostgreSQL table `vigs` | Row count, boundary samples, indexes, constraints |
| `others` | PostgreSQL table `others` | Row count, boundary samples, indexes, constraints |
| `users` | PostgreSQL auth table | Authentication success path, constraints, sensitive-data handling |
| `email_verification_codes` | PostgreSQL auth table | Structure and ownership verification if retained |

The migration implementation must enumerate the actual SQLite schema at migration time and explicitly report any source table not included in the target schema. Silent omission is not acceptable.

### 4.2 `downstream_reference` Tables

Create PostgreSQL-native task state tables equivalent to the retained chain:

| Target table | Purpose | Required indexes / constraints |
| --- | --- | --- |
| `downstream_reference_submissions` | Task lifecycle and extracted result envelope | Primary key; `(status, next_retry_at, id)` queue index; `(session_id, created_at DESC)` lookup index |
| `downstream_reference_records` | Extracted structured records per task | Primary key; foreign key to submissions with delete policy explicitly selected |
| `downstream_reference_logs` | Task lifecycle events | Primary key; foreign key to submissions; `(submission_id, created_at)` index |

Worker claiming must use PostgreSQL-safe concurrency, such as a transaction with `FOR UPDATE SKIP LOCKED`, instead of SQLite `BEGIN IMMEDIATE`.

### 4.3 Entity Normalization Tables

`backend/entity_normalization_cache.json` is replaced by two PostgreSQL tables:

```sql
CREATE TABLE entity_normalization_latest (
    id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    entity_type TEXT NOT NULL,
    normalized_key TEXT NOT NULL,
    original_text TEXT NOT NULL,
    scientific_name TEXT,
    resolved_name TEXT NOT NULL,
    match_method TEXT NOT NULL,
    confidence NUMERIC(4,3) NOT NULL DEFAULT 1.000,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    hit_count BIGINT NOT NULL DEFAULT 1,
    first_seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ux_entity_normalization_latest_key
        UNIQUE (entity_type, normalized_key)
);

CREATE TABLE entity_normalization_hits (
    id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    latest_id BIGINT REFERENCES entity_normalization_latest(id) ON DELETE SET NULL,
    entity_type TEXT NOT NULL,
    normalized_key TEXT NOT NULL,
    original_text TEXT NOT NULL,
    scientific_name TEXT,
    resolved_name TEXT NOT NULL,
    match_method TEXT NOT NULL,
    confidence NUMERIC(4,3) NOT NULL DEFAULT 1.000,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
) PARTITION BY RANGE (created_at);
```

Confirmed field boundaries:

| Field decision | Result |
| --- | --- |
| Latest online lookup | Read `entity_normalization_latest` first |
| Latest conflict key | `(entity_type, normalized_key)` |
| History behavior | Append-only; no automatic deletion |
| History partitioning | Monthly partitions |
| Online history retention | At least 12 months; older partitions may be archived without losing audit meaning |
| Latest method field | Store only latest `match_method`; method history remains in hits |
| Raw input text | Preserve `original_text` for audit |
| Request / session identifiers | Do not persist in normalization history |
| Source table / source primary key | Do not persist in normalization history |
| Metadata | Permit `metadata JSONB` in both tables; forbid secrets, full request payloads, or personal information |

### 4.4 `normalized_key` Rules

Normalization must be deterministic application code, never an LLM-generated primary key rule.

Apply these rules:

1. Unicode normalization with `NFKC`.
2. Case folding for Latin text, rather than simple lowercase only.
3. Full-width to half-width normalization.
4. Quotation mark normalization for `'`, `"`, `“”`, and `‘’`.
5. Separator and punctuation normalization.
6. Repeated whitespace and repeated separator compression.
7. Leading and trailing wrapper-symbol trimming.
8. Full-width digit normalization.
9. Accent and diacritic folding only for Latin-name or scientific-name entity types.

Do not put semantic resolution into `normalized_key`. Abbreviation expansion, common-name-to-scientific-name mapping, synonym consolidation, and taxonomic alias resolution belong to explicit mapping/resolution logic.

## 5. Static Configuration Boundary

| File | Target treatment | Reason |
| --- | --- | --- |
| `backend/config/schema_registry.json` | Retain as one manually edited Git-tracked file | It maps extracted fields to database columns; it is not mutable online state |
| `backend/scripts/db_sync.py` | Retain and repair encoding; keep reading schema registry or move access behind an equivalent stable helper | Retained downstream extraction uses its mapping behavior |
| `backend/.env` | Runtime-only, ignored, never committed | Contains deployment secrets |
| `backend/.env.example` | Retain and keep complete without secrets | Deployment template |

`schema_registry.json` must only serve extraction/import mapping. Query planning and semantic retrieval must use dedicated services and PostgreSQL entity normalization data.

## 6. Implementation Queue

Database migration work is the first implementation task. Safety gates are mandatory prerequisites where stated; they are not substitutes for the migration priority.

### Task 1: Complete PostgreSQL Migration Implementation

Modify or add:

| File | Required change |
| --- | --- |
| `backend/config.py` | Remove online reliance on `DB_PATH`, `ARTICLE_ANALYSIS_DB_PATH`, and `DOWNSTREAM_REFERENCE_DB_PATH` after cutover; keep only explicit migration-source settings if needed by transitional commands |
| `backend/database.py` | Provide stable PostgreSQL access functions for APIs, workers, migrations, and maintenance commands; remove compatibility assumptions once callers are migrated |
| `backend/scripts/migrate_rnai_sqlite_to_postgres.py` | Convert from destructive proof-of-concept to controlled migration: full source inventory, target schema migrations, transaction boundaries, repeatability policy, and explicit reports |
| `backend/scripts/verify_rnai_postgres_migration.py` | Expand from five table counts to full table inventory, counts, sample values, constraints, indexes, and mismatch reporting |
| `backend/runtime_env.py` | Keep standard `.env` loading; enforce production-required variables at startup or via a validation helper |

Migration constraints:

- SQLite is read-only during migration.
- The migration tool must not silently `DROP TABLE` in production.
- All target indexes, unique constraints, foreign keys, and check constraints must be created and validated.
- All indexes must be inventoried and reviewed for naming consistency and duplication.

### Task 2: Move `downstream_reference` State To PostgreSQL

Modify:

| File | Required change |
| --- | --- |
| `backend/backend_operator/downstream_reference_db.py` | Replace SQLite implementation with a PostgreSQL repository or supersede it with an explicitly named PostgreSQL module |
| `backend/api/downstream_reference_routes.py` | Use PostgreSQL repository calls; preserve upload, status, and cancel API contract |
| `backend/scripts/downstream_reference_worker.py` | Use PostgreSQL queue claiming and retry updates; prove recovery after process/container restart |
| `backend/services/downstream_reference_database.py` | Continue record normalization against retained schema mapping, writing through PostgreSQL state flow |
| `backend/services/downstream_reference_extractor.py` | Retain extraction orchestration; ensure task state callbacks survive repository migration |
| `backend/services/downstream_reference_aggregator.py` | Retain if referenced by extractor; verify outputs in end-to-end task test |
| `backend/services/downstream_reference_llm.py` | Retain external DeepSeek client; require non-empty API environment |
| `backend/services/downstream_reference_pdf.py` | Retain PDF parsing/OCR behavior; test with representative PDF |
| `backend/services/downstream_reference_processor.py` | Retain compatibility export only if still imported; otherwise classify for conditional deletion after reference scan |
| `backend/backend_operator/error_report.py` | Retain for downstream diagnostics; rename the configured directory away from legacy `ai_reader` terminology if practical |

### Task 3: Move Entity Normalization State To PostgreSQL

Modify:

| File | Required change |
| --- | --- |
| `backend/services/hybrid_retriever.py` | Replace JSON file reads with PostgreSQL lookup against `entity_normalization_latest` |
| `backend/entity_normalization_cache.json` | Import recoverable valid records after encoding/data review, then remove from runtime design |
| New migration/schema file under `backend/scripts/` or a migrations directory | Create `entity_normalization_latest`, monthly-partitioned `entity_normalization_hits`, and required indexes |
| New normalization helper under `backend/services/` | Implement deterministic `normalized_key` rules and write/latest-hit behavior |

### Task 4: Repair Core APIs And Security Boundaries

Modify:

| File | Required change |
| --- | --- |
| `backend/api/data_routes.py` | Fix schema helper imports and verify table/facet/schema/detail operations after PostgreSQL migration |
| `backend/api/ai_routes.py` | Make `/api/sql/execute` disabled by default or authorization-protected; add query and row/time limits |
| `backend/services/ai_service.py` | Retain planner flow; validate DeepSeek config and PostgreSQL-backed retriever context |
| `backend/services/plan_validator.py` | Retain as SQL/tool safety boundary; cover raw SQL endpoint policy if endpoint remains |
| `backend/services/tool_executor.py` | Retain PostgreSQL execution path; enforce read-only and output limits |
| `backend/api/search_routes.py` | Validate exact and fuzzy search after data migration; eliminate request-time rebuild behavior if it harms cold-start latency |
| `backend/api/stats_routes.py` | Repair mojibake; validate all aggregation endpoints and address cold cache behavior |
| `backend/api/export_routes.py` | Repair mojibake; validate actual exported content and encoding |
| `backend/api/sequence_routes.py` | Repair any mojibake; validate sequence endpoint against migrated data dependencies |
| `backend/auth/routes.py`, `backend/auth/service.py` | Validate PostgreSQL auth operations and non-empty Flask secret requirement |
| `backend/app.py` | Define production CORS allowlist and remove legacy assumptions |

### Task 5: Produce CPU-First Deployment

Modify:

| File | Required change |
| --- | --- |
| `backend/Dockerfile` | Replace CUDA base image with a suitable CPU Python runtime image |
| `backend/docker-compose.yml` | Remove GPU reservation and SQLite task DB bind mount; persist uploads/error reports; keep PostgreSQL volume; avoid public raw database exposure |
| `backend/config/supervisord.conf` | Remove `articleanalysis-worker`; retain Gunicorn and `downstream-reference-worker`; tune Gunicorn workers to deployed CPU |
| `backend/.dockerignore` | Exclude `.env`, databases, backups, WAL/SHM, uploads, error reports, caches, logs, and `_pg_migration` exports |
| `.gitignore` | Ensure all local secrets, runtime databases, migration exports, caches, uploads, reports, logs, and quarantine storage remain untracked |

Production-required environment variables:

```text
DEEPSEEK_API_KEY
DEEPSEEK_API_BASE=https://api.deepseek.com
DEEPSEEK_MODEL
FLASK_SECRET_KEY
POSTGRES_HOST
POSTGRES_PORT
POSTGRES_DB
POSTGRES_USER
POSTGRES_PASSWORD
```

Optional variables include `POSTGRES_DSN`, `DOWNSTREAM_REFERENCE_MAX_UPLOAD_MB`, `DOWNSTREAM_REFERENCE_MAX_PAGES`, and `DOWNSTREAM_REFERENCE_TASK_TIMEOUT_SECONDS`.

## 7. Verification Plan

### 7.1 Migration And Schema Verification Scripts

Required scripts or script updates:

| File | Role after implementation |
| --- | --- |
| `backend/scripts/migrate_rnai_sqlite_to_postgres.py` | Transitional migration executable; read SQLite, write PostgreSQL only during controlled cutover |
| `backend/scripts/verify_rnai_postgres_migration.py` | Authoritative migration consistency check |
| `backend/scripts/verify_ai_routing.py` | Rewrite to current `services.ai_service` interface or delete if fully superseded by acceptance tests |
| `backend/scripts/verify_ai_acceptance.py` | Rewrite to current API/service interface and retain as AI regression test |
| `backend/scripts/ai_acceptance_cases.json` | Retain as test data after checking encoding and route relevance |

The migration verifier must check:

1. Full source table inventory and explicit inclusion/exclusion report.
2. Row counts for each migrated business and authentication table.
3. At least 3 deterministic random samples and 3 boundary samples per principal table.
4. Boundary samples covering `NULL`, long text, and special characters.
5. Every PostgreSQL index, foreign key, unique constraint, and check constraint.
6. Index naming consistency and duplicate index detection.
7. Encoding preservation for Chinese or mixed-language content.

### 7.2 Core Success-Path API Verification

These endpoints require real successful operations:

| API area | Endpoints / flows to verify |
| --- | --- |
| Authentication | `GET /api/auth/me`, `POST /api/auth/register`, `POST /api/auth/login`, `POST /api/auth/logout` using disposable verification data |
| Data | `GET /api/<table>`, `GET /api/<table>/facets`, `GET /api/<table>/schema`, `GET /api/<table>/heatmap_light`, `GET /api/<table>/<row_id>` for representative tables |
| Search | `GET /api/search` exact case; `GET /api/fuzzy-search` fuzzy case; `POST /api/highlight_sequence` |
| Statistics | `GET /api/stats/home`, `/api/stats/pests`, `/api/stats/genes`, `/api/stats/radial-tree`, `/api/stats/sankey` |
| Sequence | `POST /api/blastn` with a known representative input |
| Export | `GET /api/download/all`; `GET /api/download/<table>/<fmt>` and inspect generated file fields, encoding, and row content |
| AI | `POST /api/ai/chat` for explanation mode, database query mode, and clarification mode |
| Downstream reference | `POST /api/downstream_reference/extract`, `GET /api/downstream_reference/tasks/<id>`, `POST /api/downstream_reference/tasks/<id>/cancel`; test completion and failure/retry paths |

Special policy check:

- `POST /api/sql/execute` must be verified as disabled or access-controlled in production mode; unauthenticated arbitrary execution must not be accepted.

### 7.3 Restart Recovery Verification

After successful API validation:

1. Restart the application and worker containers while preserving PostgreSQL and persistent file volumes.
2. Re-run core read APIs and auth session behavior as appropriate.
3. Prove a queued or processing `downstream_reference` task can be polled and completed or deterministically recovered after restart.
4. Prove task logs/results remain in PostgreSQL after restart.
5. Prove exports remain correct after restart.

## 8. File-Level Retain And Modify List

These files are part of the retained target backend and must not be removed as legacy cleanup:

| File | Target action |
| --- | --- |
| `backend/app.py` | Modify and retain |
| `backend/config.py` | Modify and retain |
| `backend/database.py` | Modify and retain |
| `backend/runtime_env.py` | Retain and harden |
| `backend/schema_service.py` | Retain; use as schema-query boundary |
| `backend/analytics.py` | Retain only if used by verified stats flow; otherwise route through conditional deletion review |
| `backend/search_index.py` | Retain and verify search indexing/performance |
| `backend/search_text.py` | Retain and verify normalization behavior |
| `backend/sql_utils.py` | Retain if active SQL path imports it; otherwise conditional deletion |
| `backend/table_metadata.py` | Retain if active data/stats path imports it; otherwise conditional deletion |
| `backend/api/ai_routes.py` | Modify and retain |
| `backend/api/data_routes.py` | Modify and retain |
| `backend/api/downstream_reference_routes.py` | Modify and retain |
| `backend/api/export_routes.py` | Modify and retain |
| `backend/api/search_routes.py` | Modify and retain |
| `backend/api/sequence_routes.py` | Modify and retain |
| `backend/api/stats_routes.py` | Modify and retain |
| `backend/auth/__init__.py` | Retain |
| `backend/auth/routes.py` | Verify and retain |
| `backend/auth/service.py` | Verify and retain |
| `backend/backend_operator/downstream_reference_db.py` | Replace SQLite internals or replace module with PostgreSQL repository before removing old implementation |
| `backend/backend_operator/error_report.py` | Retain |
| `backend/scripts/db_sync.py` | Repair and retain for downstream mapping |
| `backend/scripts/downstream_reference_worker.py` | Modify and retain |
| `backend/services/ai_service.py` | Modify/verify and retain |
| `backend/services/answer_summarizer.py` | Retain if called by response flow; otherwise conditional deletion |
| `backend/services/hybrid_retriever.py` | Modify and retain |
| `backend/services/plan_validator.py` | Retain |
| `backend/services/response_synthesizer.py` | Retain |
| `backend/services/result_normalizer.py` | Retain if referenced after repair; otherwise conditional deletion |
| `backend/services/sql_builder.py` | Retain |
| `backend/services/tool_executor.py` | Retain |
| `backend/services/sequence_service.py` | Retain |
| `backend/services/downstream_reference_aggregator.py` | Retain |
| `backend/services/downstream_reference_database.py` | Retain |
| `backend/services/downstream_reference_extractor.py` | Retain |
| `backend/services/downstream_reference_llm.py` | Retain |
| `backend/services/downstream_reference_pdf.py` | Retain |
| `backend/config/schema_registry.json` | Retain as static configuration |
| `backend/Dockerfile` | Modify and retain |
| `backend/docker-compose.yml` | Modify and retain |
| `backend/config/supervisord.conf` | Modify and retain |
| `backend/.env.example` | Retain as secret-free configuration template |

## 9. File-Level Cleanup Plan

No cleanup execution occurs until PostgreSQL migration and the validation plan above pass.

### 9.1 Fixed Reason Labels

Only these five deletion-reason labels are used:

| Label | Meaning |
| --- | --- |
| `旧链路弃用` | Belongs solely to the removed `articleanalysis` / old AI reader pipeline |
| `重复实现` | Duplicate implementation superseded by the retained path |
| `迁移后无用` | SQLite-era or transitional artifact with no post-cutover runtime role |
| `运行产物` | Generated local data, caches, reports, or runtime files |
| `敏感文件` | Secret-bearing or sensitive exported data that must not be committed or deployed |

Action classes are only `必须删除` and `条件删除`. There is no separate `待确认` label. A conditional item cannot be deleted unless verification produces an explicit no-runtime-dependency result and the proposed action is reviewed.

### 9.2 Must Delete After Validation

| File / path | Reason label | Why removal is mandatory |
| --- | --- | --- |
| `backend/api/document_routes.py` | `旧链路弃用` | Defines the removed `articleanalysis` HTTP workflow and is not registered by current `app.py` |
| `backend/backend_operator/articleanalysis_db.py` | `旧链路弃用` | SQLite task database for removed chain |
| `backend/scripts/articleanalysis_worker.py` | `旧链路弃用` | Worker for removed chain; currently still configured in Supervisor |
| `backend/scripts/rag_extractor.py` | `旧链路弃用` | Old extractor imported by `articleanalysis_worker` |
| `backend/scripts/document_parser.py` | `旧链路弃用` | Parser dependency of old extractor |
| `backend/services/llm_engine.py` | `旧链路弃用` | DeepSeek extractor dependency of old `rag_extractor` path |
| `backend/articleanalysis.db` | `旧链路弃用` | Removed chain runtime database |
| `backend/uploads/articleanalysis_pdfs/` | `旧链路弃用` | Removed chain uploaded documents |
| `backend/error_reports/ai_reader/*_articleanalysis_*.json` | `旧链路弃用` | Removed chain diagnostics only |
| `backend/downstream_reference.db` | `迁移后无用` | Task state is migrated to PostgreSQL |
| `backend/downstream_reference.db-wal` | `运行产物` | SQLite WAL no longer exists in target runtime |
| `backend/downstream_reference.db-shm` | `运行产物` | SQLite shared-memory state no longer exists in target runtime |
| `backend/entity_normalization_cache.json` | `迁移后无用` | Replaced by PostgreSQL normalization tables after reviewed import |
| `backend/rnai.db` | `迁移后无用` | Source SQLite database is removed from deployment/runtime after full validated migration and separate offline backup |
| `backend/rnai.db.before_prediction_import.bak` | `运行产物` | Old SQLite backup outside target deployment after offline backup policy is satisfied |
| `backend/rnai_corrupted.db` | `运行产物` | Corrupted recovery artifact outside target deployment |
| `backend/inspect.db` | `旧链路弃用` | Obsolete inspect/article-analysis intermediate store |

### 9.3 Conditional Delete Or PostgreSQL Rewrite

Each path below must either be rewritten for PostgreSQL because its workflow is still required, or deleted after verification confirms no retained usage. It must not remain as a SQLite-capable operational command.

| File | Reason label if deleted | Required decision / condition |
| --- | --- | --- |
| `backend/backend_operator/db_import.py` | `迁移后无用` | Rewrite as PostgreSQL import workflow if bulk import remains required; otherwise delete |
| `backend/backend_operator/db_cleanup.py` | `迁移后无用` | Rewrite only if cleanup operation remains required |
| `backend/backend_operator/doi_manager.py` | `迁移后无用` | Rewrite if DOI maintenance remains an operator workflow |
| `backend/backend_operator/orders_update.py` | `迁移后无用` | Rewrite if order normalization remains required |
| `backend/backend_operator/structures_update.py` | `迁移后无用` | Rewrite if structure updates remain required |
| `backend/backend_operator/taxonomy_manager.py` | `迁移后无用` | Rewrite if taxonomy updates remain required |
| `backend/backend_operator/sequences_extract.py` | `迁移后无用` | Rewrite if sequence extraction remains required |
| `backend/backend_operator/update_db_from_csv.py` | `迁移后无用` | Rewrite only if CSV patch workflow remains supported |
| `backend/backend_operator/backfill_others_rna_pesticide_sequence.py` | `迁移后无用` | Convert to PostgreSQL migration/backfill or delete after one-time completion |
| `backend/backend_operator/inspect_db.py` | `重复实现` | Delete when articleanalysis compatibility layer is removed |
| `backend/backend_operator/inspect_data_download.py` | `旧链路弃用` | Delete with articleanalysis workflow |
| `backend/backend_operator/inspect_data_upload.py` | `旧链路弃用` | Delete with articleanalysis workflow |
| `backend/scripts/backend_operator/download_inspect_data.py` | `旧链路弃用` | Delete if not referenced by retained operations |
| `backend/scripts/backend_operator/upload_inspect_data.py` | `旧链路弃用` | Delete if not referenced by retained operations |
| `backend/scripts/import_csv.py` | `迁移后无用` | Replace with PostgreSQL importer only if CSV re-initialization remains necessary |
| `backend/scripts/update_doi.py` | `迁移后无用` | Rewrite or delete with DOI workflow decision |
| `backend/scripts/generate_species_dict.py` | `迁移后无用` | Rewrite to PostgreSQL if report remains useful |
| `backend/scripts/export_mrna.py` | `迁移后无用` | Rewrite to PostgreSQL if export is a retained operator requirement |
| `backend/scripts/analyze_gene_types.py` | `迁移后无用` | Rewrite or delete after confirming analytics requirement |
| `backend/check_db_status.py` | `迁移后无用` | Replace with PostgreSQL health command or delete |
| `backend/get_schema.py` | `迁移后无用` | Replace with PostgreSQL/schema-service command or delete |
| `backend/rebuild_db.py` | `迁移后无用` | Delete after production schema migration workflow exists |
| `backend/update_db_from_csv.py` | `迁移后无用` | Delete or replace with one canonical PostgreSQL importer |
| `backend/verify_update.py` | `迁移后无用` | Replace with PostgreSQL validation or delete |
| `backend/inspect_db.py` | `旧链路弃用` | Delete after old inspect route/data path is removed |
| `backend/services/downstream_reference_processor.py` | `重复实现` | Delete only if reference scan confirms the export wrapper is unused |

### 9.4 Runtime And Sensitive Artifacts

| Path | Reason label | Treatment |
| --- | --- | --- |
| `backend/.env` | `敏感文件` | Retain locally or on cloud secret storage only; never Git-track or copy to image |
| `backend/_pg_migration/*.csv` | `敏感文件` | Keep outside Git/image; may include user or data exports; destroy or archive securely after verification |
| `backend/**/__pycache__/` and `backend/**/*.pyc` | `运行产物` | Remove from tracking and prevent re-entry |
| `backend/uploads/downstream_reference_pdfs/` | `运行产物` | Do not delete as legacy code; keep as persistent production data under retention policy |
| `backend/error_reports/ai_reader/*_downstream_reference_*.json` | `运行产物` | Keep only as needed for diagnostics/retention; do not remove with articleanalysis reports |

## 10. Cleanup Execution Guardrails

Before deleting any must-delete or conditionally approved item:

1. Review complete `git status --short --untracked-files=all`.
2. Create a Git checkpoint containing source code, migration scripts, verification scripts, and planning documents including this file.
3. Exclude `.env`, databases, backups, CSV exports, WAL/SHM, uploads, reports, caches, logs, and quarantine content from that commit.
4. Back up required source data and runtime state outside Git before any destructive operation.
5. Create a quarantine location that is Git-ignored and backed up separately.
6. Preserve original relative path, file size, checksum, action class, and one of the five fixed reason labels for each quarantined item.
7. Move only approved literal paths to quarantine; do not use broad recursive cleanup against `backend/`.
8. For conditional deletion, require the validation script's explicit no-runtime-dependency result and a reviewed deletion recommendation.
9. Delete from quarantine only after the relevant API and restart validations pass.

## 11. Completion Criteria

The architecture migration is complete only when all conditions below hold:

- PostgreSQL is the only online database used by retained APIs, retained workers, and retained maintenance tools.
- No retained Python module opens `rnai.db`, `downstream_reference.db`, `articleanalysis.db`, or `inspect.db`.
- `downstream_reference` survives container restart with task state and result integrity.
- Entity normalization reads and writes PostgreSQL tables and follows the confirmed normalization rules.
- `schema_registry.json` remains a single reviewed static mapping file.
- CPU-first Docker deployment starts without GPU-specific prerequisites.
- Required secrets are non-empty at runtime and remain outside Git and Docker build context.
- Every exposed API passes its assigned migration verification.
- Full schema verification covers all indexes, foreign keys, unique constraints, check constraints, naming consistency, and duplicate indexes.
- Legacy pipeline files and runtime artifacts have been cleaned only through the guarded deletion process.

