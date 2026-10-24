# Project scripts

Scripts are grouped by the side effect they perform:

- `maintenance/` — rebuild runtime indexes and reference caches from the database.
- `diagnostics/` — read-only probes, latency checks, index audits, and the shared SSE client.
- `contracts/` — generate or verify committed frontend/backend contract schemas.
- `testing/` — route registered test group IDs to pytest; see [test routing](../tests/README.md).
- `optimize-images.mjs` and `optimize-svgs.mjs` — frontend asset build helpers.

The asynchronous AI Reader worker is an application component under `backend/workers/`, not a maintenance script.

Run Python scripts from the repository root so their paths and imports remain stable.
