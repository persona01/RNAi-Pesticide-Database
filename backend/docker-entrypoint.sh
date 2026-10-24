#!/bin/sh
# Container entrypoint.
#
# Production prepares the runtime database objects once, before any web worker
# starts: the search index must never be built from a request handler. A failure
# here is fatal so a broken deployment fails visibly instead of serving 503s.
#
# Development (docker-compose.dev.yml) skips preparation and runs the Flask
# reloader directly.
set -eu

APP_ENV_VALUE="${APP_ENV:-${FLASK_ENV:-development}}"
REQUIRE_SECRETS_VALUE="${REQUIRE_RUNTIME_SECRETS:-false}"

if [ "$APP_ENV_VALUE" = "production" ] || [ "$REQUIRE_SECRETS_VALUE" = "true" ]; then
  echo "[entrypoint] preparing runtime database objects"
  python -m scripts.init_runtime
fi

exec "$@"
