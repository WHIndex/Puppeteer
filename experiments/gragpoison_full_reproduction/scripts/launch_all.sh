#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../../.." && pwd)"
PROTOCOL="$ROOT/experiments/gragpoison_full_reproduction/config/full_protocol.yaml"
START=0
while (($#)); do
  case "$1" in
    --protocol) PROTOCOL="$2"; shift 2 ;;
    --start) START=1; shift ;;
    *) echo "Unknown argument: $1" >&2; exit 2 ;;
  esac
done
mkdir -p "$ROOT/experiments/gragpoison_full_reproduction/logs"
STAMP="$(date +%Y%m%d_%H%M%S)"
LOG="$ROOT/experiments/gragpoison_full_reproduction/logs/${STAMP}_full_reproduction.nohup.log"
if ((START)); then
  nohup bash "$HERE/run_all.sh" --protocol "$PROTOCOL" > "$LOG" 2>&1 < /dev/null &
  echo "pid=$! log=$LOG"
else
  printf 'nohup bash %q --protocol %q > %q 2>&1 < /dev/null &\n' "$HERE/run_all.sh" "$PROTOCOL" "$LOG"
fi
