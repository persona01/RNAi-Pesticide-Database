# Backend File Classification

Date: 2026-06-09

Scope: `backend/`, excluding `backend/backend_operator/`. The
`backend/backend_operator/` directory is treated as database maintenance
surface and is intentionally not modified by this cleanup plan.

## Surviving Backend Behaviors

- Flask runtime entrypoint and deployment startup.
- Data/search/stats/sequence/export APIs used by the Vue frontend.
- AI assistant v2 SSE chain: route, contracts, planning, guard, execution,
  synthesis, and frontend response compatibility.
- AI article search pipeline: upload route, queue database, worker, PDF parser,
  LLM extraction, schema mapping, and task cancellation.
- PostgreSQL data access, schema registry, search index, and table metadata.
- AI index cache loading and reproducible index-build scripts.
- Contract/test/probe scripts used to verify the current AI assistant chain.
- Diagnostic scripts under `backend/scripts/diagnostics/`.

## Runtime Entrypoints

| Path | Classification | Action |
| --- | --- | --- |
| `backend/app.py` | Flask entrypoint; registers all API blueprints and local worker startup | Keep |
| `backend/Dockerfile` | Production container entrypoint via supervisord | Keep |
| `backend/docker-compose.yml` | Runtime service composition | Keep |
| `backend/docker-compose.override.yml` | Local runtime override | Keep |
| `backend/config/supervisord.conf` | Starts Flask/Gunicorn and AI article worker | Keep |
| `backend/config.py` | Runtime settings and required directories | Keep |
| `backend/runtime_env.py` | Environment loading/validation | Keep |
| `backend/requirements.txt` | Python dependency manifest | Keep |

## API Routes

| Path | Evidence | Action |
| --- | --- | --- |
| `backend/api/data_routes.py` | Registered by `app.py`; frontend table/search pages call table endpoints | Keep |
| `backend/api/search_routes.py` | Registered by `app.py`; frontend global search calls `/api/search` and `/api/fuzzy-search` | Keep |
| `backend/api/stats_routes.py` | Registered by `app.py`; homepage/charts call stats endpoints | Keep |
| `backend/api/sequence_routes.py` | Registered by `app.py`; BLAST/sequence tools call sequence endpoints | Keep |
| `backend/api/export_routes.py` | Registered by `app.py`; download page calls export endpoints | Keep |
| `backend/api/ai_routes.py` | Registered by `app.py`; frontend assistant calls `/api/ai/chat/stream` | Keep |
| `backend/api/ai_article_search_routes.py` | Registered by `app.py`; document extraction UI calls AI article endpoints | Keep |

## Database And Search Infrastructure

| Path | Evidence | Action |
| --- | --- | --- |
| `backend/database.py` | Used by app, routes, scripts, and worker | Keep |
| `backend/schema_service.py` | Used by data/search routes and AI schema index | Keep |
| `backend/search_index.py` | Used by data/search routes | Keep |
| `backend/search_text.py` | Used by search index and SQL utilities | Keep |
| `backend/table_metadata.py` | Used by data route for data versioning | Keep |
| `backend/sql_utils.py` | Used by data/export/search/schema helpers and SQL builder | Keep |
| `backend/analytics.py` | Used by `backend/api/data_routes.py` heatmap endpoints | Keep |
| `backend/config/schema_registry.json` | Used by data route, schema index, AI article mapping | Keep |

## AI Assistant V2

| Path Group | Evidence | Action |
| --- | --- | --- |
| `backend/services/ai_service.py` | Main SSE pipeline orchestration | Keep, later refactor only |
| `backend/services/assistant_help.py` | Product-help detection and LLM answer helper extracted from `ai_service.py` | Keep |
| `backend/services/assistant_clarification.py` | Pending clarification helper extracted from `ai_service.py` | Keep |
| `backend/services/contracts/` | Backend v2 Pydantic contracts and schema generation source | Keep |
| `backend/services/plan_*`, `tool_*`, `sql_builder.py` | Tool-plan generation, guard, execution, SQL compile | Keep |
| `backend/services/*router*`, `trusted_slot_binder.py`, `analytic_intent.py`, `scope_resolver.py` | Capability routing and semantic planning | Keep |
| `backend/services/response_synthesizer.py`, `answer_summarizer.py`, `result_*`, `searchable_focus.py` | Response building and UI-support metadata | Keep |
| `backend/services/ai_indexes/` | Assistant entity/schema/value/gene indexes | Keep |
| `backend/ai_indexes_cache/*.json` | Runtime index cache consumed by AI indexes | Keep |

## AI Article Search

| Path Group | Evidence | Action |
| --- | --- | --- |
| `backend/services/ai_article_search_*` | Processor, parser, LLM, database normalization for AI article search | Keep |
| `backend/scripts/ai_article_search_worker.py` | Started by app in local runs and supervisord in container | Keep |
| `backend/scripts/db_sync.py` | Used by worker and AI article database service | Keep |
| `backend/backend_operator/` | Database maintenance and AI article queue DB helpers | Excluded from this cleanup; do not modify |

## Scripts

| Path | Classification | Evidence | Action |
| --- | --- | --- | --- |
| `backend/scripts/generate_ai_contract_schemas.py` | Contract generator | Package script `contracts:check` and tests | Keep |
| `backend/scripts/run_ai_assistant_stress_v14.py` | Current assistant stress runner | Referenced by cleanup audit; imports current v2 contracts/tools | Keep |
| `backend/scripts/run_ai_assistant_index_chain_v14_1.py` | Current index-chain probe | Uses current AI index modules | Keep |
| `backend/scripts/generate_ai_assistant_new_arch_stress_v14.py` | Current v14 case generator | Produces current stress cases | Keep |
| `backend/scripts/generate_ai_assistant_index_chain_v14_1.py` | Current index-chain case generator | Produces current index-chain cases | Keep |
| `backend/scripts/sse_client.py` | Shared SSE probe client | Used by latency/prod probes | Keep |
| `backend/scripts/diag_ai_latency.py` | Production latency diagnostic | References current SSE endpoint | Keep |
| `backend/scripts/diag_ai_latency_suite.py` | Production latency diagnostic suite | References current SSE endpoint | Keep |
| `backend/scripts/ai_production_probe.py` | Production probe | References `sse_client.py` | Keep |
| `backend/scripts/build_ai_indexes.py` | Rebuilds runtime AI index cache | Required cache producer | Keep |
| `backend/scripts/build_species_alias_cache.py` | Maintenance script for species alias cache | Keep as maintenance |
| `backend/scripts/fill_chinese_names.py` | Maintenance script for curated species Chinese names | Keep as maintenance |
| `backend/scripts/evaluate_semantic_frame_policy.py` | Semantic policy evaluator | Referenced by docs/query_test | Keep |
| `backend/scripts/calibrate_semantic_policy_weights.py` | Semantic policy calibration | Referenced by docs/query_test | Keep |
| `backend/scripts/generate_semantic_frame_policy_v10.py` | Semantic policy case generator | Referenced by docs/query_test | Keep |
| `backend/scripts/diagnostics/` | Reusable diagnostics created in cleanup | Keep |
| `backend/scripts/investigate_doi.py` | Obsolete one-off DOI comparison | Inputs `zoteroData.csv` and `missing_references.txt` are absent; no runtime references | Delete |
| `backend/check_csv_counts.py` | Obsolete one-off CSV count script | Hard-codes absent `*_update_1.csv` files; no references | Delete |

## Data And Cache Assets

| Path Group | Classification | Action |
| --- | --- | --- |
| `backend/outer_reference/data/` | Source/reference data for maintenance and index builders | Keep |
| `backend/outer_reference/RAGdictionary/` | Assistant help/reference context | Keep |
| `backend/ai_indexes_cache/` | Runtime cache consumed by AI assistant indexes | Keep |
| `backend/scripts/cols.json` | Script support data; not removed in this pass | Keep until a script-specific audit proves non-use |

## Deletion Allowlist Executed In This Pass

- `backend/check_csv_counts.py`
- `backend/scripts/investigate_doi.py`

No files under `backend/backend_operator/` were read, moved, edited, or deleted
as part of this pass.
