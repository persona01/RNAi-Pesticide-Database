# RNAi-based Pesticide Database

A modern, high-performance database for plant RNA interference pesticides.

## Documentation
All maintenance and deployment guides have been moved to the [`docs/`](docs/) directory:
- [Server Upload Guide](docs/server_upload_guide.md): Build, upload, Docker, and Nginx setup.
- [Deployment Guide](docs/deploy_ops.md): Tmux, Docker, and GPU monitoring.
- [Data Maintenance](docs/data_maintenance.md): Standard workflow for updating DB records.
- [Debugging Guide](docs/bug_investigation.md): How to troubleshoot backend 500 errors.
- [Search Normalization Guide](docs/search_normalization_guide.md): Search text cleanup rules and matching behavior.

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
docker compose up -d
```
This loads `docker-compose.override.yml` automatically, switches the backend to Flask dev mode, and mounts local source code so Python edits take effect without rebuilding the image. If you change `Dockerfile` or `requirements.txt`, run `docker compose up -d --build` once.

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
