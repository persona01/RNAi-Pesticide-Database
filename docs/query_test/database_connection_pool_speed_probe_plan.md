# Database Connection Pool Speed Probe Plan

This probe set measures database initialization latency and steady-state retrieval latency after the PostgreSQL connection pool is enabled.

The purpose is not correctness coverage. It is to verify that the backend starts cleanly, acquires pooled connections quickly, and does not regress on the high-frequency database paths used by the site, AI assistant, and downstream extractor.

## What to measure

For each probe, record:

- startup pool initialization time
- first-query latency after backend boot
- warm-query latency after the pool has already been used
- p50 / p95 latency across repeated runs
- pool timeout or pool exhaustion errors
- whether the request hits the intended database path

## Probe tiers

### Tier 0 - Pool bootstrap

Measures backend startup plus the first successful PostgreSQL connection pool initialization.

### Tier 1 - Single read

Simple reads against one table or one metadata endpoint.

### Tier 2 - Multi-read page load

Requests that pull more than one database-backed payload during a single page load.

### Tier 3 - Write or queue flow

Submission, queue, and worker-related paths that touch the database in write mode.

## Design rules

1. Keep one dominant database behavior per probe.
2. Compare cold and warm runs using the same dataset and backend build.
3. Do not mix latency checks with result correctness checks in the same acceptance rule.
4. Use the same request shape repeatedly when comparing pool reuse.
5. Include the AI assistant and downstream extractor paths because they also depend on the shared PostgreSQL layer.

## Recommended reporting fields

For each run, record:

- `case_id`
- `phase`
- `endpoint_or_callsite`
- `cold_ms`
- `warm_ms`
- `p50_ms`
- `p95_ms`
- `error_count`
- `pool_wait_count`
- `notes`

## Acceptance interpretation

- The backend should fail fast if the pool cannot be created.
- Warm reads should be noticeably cheaper than cold startup reads.
- Repeated reads should not show connection churn symptoms.
- AI and downstream extractor paths should reuse the same pool without starving the main read APIs.

