#!/usr/bin/env bash
# Start one AgriShield component on 127.0.0.1 (configuration from .env in the repo root).
#   scripts/run_service.sh drone|iot|weather|resource|orchestrator [extra uvicorn args]
set -euo pipefail
cd "$(dirname "$0")/.."
name="${1:?usage: run_service.sh drone|iot|weather|resource|orchestrator}"
shift
case "$name" in
  drone)        module=services.drone_service.app.main;    port="${DRONE_SERVICE_PORT:-8001}" ;;
  iot)          module=services.iot_service.app.main;      port="${IOT_SERVICE_PORT:-8002}" ;;
  weather)      module=services.weather_service.app.main;  port="${WEATHER_SERVICE_PORT:-8003}" ;;
  resource)     module=services.resource_service.app.main; port="${RESOURCE_SERVICE_PORT:-8004}" ;;
  orchestrator) module=services.orchestrator.app.main;     port="${ORCHESTRATOR_PORT:-8000}" ;;
  *) echo "unknown component: $name" >&2; exit 2 ;;
esac
mkdir -p data
PYTHON="${PYTHON:-$( [ -x .venv/bin/python ] && echo .venv/bin/python || echo python )}"
exec "$PYTHON" -m uvicorn "$module:create_app" --factory --host 127.0.0.1 --port "$port" "$@"
