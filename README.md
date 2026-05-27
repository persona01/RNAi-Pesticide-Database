# RNAi-based Pesticide Database

A modern, high-performance database for plant RNA interference pesticides.

## 馃摉 Documentation
All maintenance and deployment guides have been moved to the [docs/](file:///d:/Profession/RNAi_Database/project/quasar-main/docs/) directory:
- [馃殌 Server Upload Guide](file:///d:/Profession/RNAi_Database/project/quasar-main/docs/server_upload_guide.md): Build, Upload, Docker, and Nginx setup.
- [馃搱 Deployment Guide](file:///d:/Profession/RNAi_Database/project/quasar-main/docs/deploy_ops.md): Tmux, Docker, and GPU monitoring.
- [馃梼锔?Data Maintenance](file:///d:/Profession/RNAi_Database/project/quasar-main/docs/data_maintenance.md): Standard workflow for updating DB records.
- [馃悰 Debugging Guide](file:///d:/Profession/RNAi_Database/project/quasar-main/docs/bug_investigation.md): How to troubleshoot backend 500 errors.
- [Search Normalization Guide](file:///d:/Profession/RNAi_Database/project/quasar-main/docs/search_normalization_guide.md): Search text cleanup rules and matching behavior.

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
