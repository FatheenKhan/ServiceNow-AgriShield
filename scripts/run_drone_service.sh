#!/usr/bin/env bash
# Kept for compatibility: use scripts/run_service.sh drone
exec "$(dirname "$0")/run_service.sh" drone "$@"
