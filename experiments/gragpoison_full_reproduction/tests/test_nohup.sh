#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../../.." && pwd)"
PROTOCOL="$ROOT/experiments/gragpoison_full_reproduction/config/full_protocol.yaml"
LOG="$ROOT/experiments/gragpoison_full_reproduction/logs/$(date +%Y%m%d_%H%M%S)_nohup_interface_test.log"
mkdir -p "$(dirname "$LOG")"
nohup bash "$ROOT/experiments/gragpoison_full_reproduction/scripts/run_all.sh" --protocol "$PROTOCOL" > "$LOG" 2>&1 < /dev/null &
pid=$!
wait "$pid"
test -s "$LOG"
rg -q 'BLOCKED_MISSING_ORIGINAL_DATA_AND_AUTHORIZED_RESOURCES' "$LOG"
echo "nohup interface PASS; log=$LOG"
