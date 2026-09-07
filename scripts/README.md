# Project scripts

Scripts are grouped by the side effect they perform:

- `maintenance/` — rebuild runtime indexes and reference caches from the database.
- `diagnostics/` — read-only probes, latency checks, index audits, and the shared SSE client.
- `contracts/` — generate or verify committed frontend/backend contract schemas.
- `optimize-images.mjs` and `optimize-svgs.mjs` — frontend asset build helpers.

Run Python scripts from the repository root so their paths and imports remain stable.
