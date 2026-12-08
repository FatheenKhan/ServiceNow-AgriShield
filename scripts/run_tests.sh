#!/usr/bin/env bash
# Run the Python service tests and the offline ServiceNow script logic tests.
set -euo pipefail
cd "$(dirname "$0")/.."
python -m pytest
if command -v node >/dev/null 2>&1; then
  node --test servicenow/tests/*.test.js
else
  echo "node not found: skipping offline ServiceNow script tests" >&2
fi
