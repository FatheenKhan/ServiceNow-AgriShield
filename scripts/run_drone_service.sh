#!/usr/bin/env bash
# Start the simulated Drone Management API on http://localhost:8001 (docs at /docs).
# Run from anywhere; configuration is read from .env in the repository root.
set -euo pipefail
cd "$(dirname "$0")/.."
PORT="${DRONE_SERVICE_PORT:-8001}"
exec python -m uvicorn services.drone_service.app.main:create_app --factory --host 127.0.0.1 --port "$PORT" "$@"
