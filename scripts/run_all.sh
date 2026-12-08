#!/usr/bin/env bash
# Start the four simulated systems and the orchestrator (UI at http://127.0.0.1:8000).
# Logs go to data/logs/<name>.log. Ctrl+C stops everything.
# Build the UI first: (cd ui && npm install && npm run build)
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p data/logs
pids=()
trap 'kill "${pids[@]}" 2>/dev/null; wait' INT TERM EXIT
for name in drone iot weather resource orchestrator; do
  scripts/run_service.sh "$name" >"data/logs/$name.log" 2>&1 &
  pids+=("$!")
  echo "started $name (log: data/logs/$name.log)"
done
echo "Control Centre: http://127.0.0.1:8000"
wait
