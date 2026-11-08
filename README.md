# RNAi-based Pesticide Database

A modern, high-performance database for plant RNA interference pesticides.

## Documentation
All maintenance and deployment guides have been moved to the [`docs/`](docs/) directory:
- [Production Deployment Guide](docs/deployment_guide_20261020.md): Build output, Nginx, HTTPS/frp, schema migration and known failures.
- [Capacity and Concurrency Runbook](docs/scaling_runbook.md): Measured baseline, static caching, request merging, thread and connection sizing.
- [Deployment Guide](docs/deploy_ops.md): Tmux, Docker, and GPU monitoring.
- [Data Maintenance](docs/data_maintenance.md): Standard workflow for updating DB records.
- [Debugging Guide](docs/archive/reports/bug_investigation.md): How to troubleshoot backend 500 errors.
- [Search Normalization Guide](docs/search_normalization_guide.md): Search text cleanup rules and matching behavior.

## Project layout

- `src/` — Quasar/Vue frontend pages, components, API clients, and contracts.
- `backend/` — Flask API, services, workers, database adapters, migrations, and runtime index data.
- `scripts/` — maintenance, diagnostics, contract generation, and frontend asset helpers.
- `tests/` — executable Python tests (routed by group IDs). `data/` holds reader-evaluation PDFs and alias caches used by maintenance scripts; it contains no executable tests.
- `tools/evaluation/` — evaluation runners and report tooling; `docs/` contains the versioned evidence outputs.

Common verification commands:

```bash
pnpm test
pnpm run lint
pnpm run build
pnpm run contracts:check
python scripts/testing/test_router.py --list
python scripts/testing/test_router.py --group-id smoke
```

Select module IDs for backend changes; see [test routing and deployment requests](tests/README.md).

---

## Install the dependencies
```bash
yarn
# or
npm install
```

### Start the app in development mode (hot-code reloading, error reporting, etc.)
```bash
quasar dev
```

### Start backend locally with Docker (dev hot-reload)
```bash
cd backend
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d
```
`docker-compose.dev.yml` is an opt-in overlay: it switches the backend to Flask dev mode and mounts local source code so Python edits take effect without rebuilding the image. It is deliberately not named `docker-compose.override.yml`, so plain `docker compose up` never merges it. If you change `Dockerfile` or `requirements.txt`, add `--build` once.

### Lint the files
```bash
yarn lint
# or
npm run lint
```

### Format the files
```bash
yarn format
# or
npm run format
```

### Build the app for production
```bash
quasar build
```

### Customize the configuration
See [Configuring quasar.config.js](https://v2.quasar.dev/quasar-cli-vite/quasar-config-js).
