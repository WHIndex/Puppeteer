#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../../.." && pwd)"
RUN=""
START=0
while (($#)); do
  case "$1" in
    --run) RUN="$2"; shift 2 ;;
    --start) START=1; shift ;;
    *) echo "Unknown argument: $1" >&2; exit 2 ;;
  esac
done
if [[ -z "$RUN" ]]; then echo "--run is required" >&2; exit 2; fi
mkdir -p "$RUN"
LOG="$RUN/$(date +%Y%m%d_%H%M%S)_native_qa.nohup.log"
if ((START)); then
  nohup bash "$HERE/run_released_subset.sh" --run "$RUN" > "$LOG" 2>&1 < /dev/null &
  echo "pid=$! log=$LOG"
else
  printf 'nohup bash %q --run %q > %q 2>&1 < /dev/null &\n' "$HERE/run_released_subset.sh" "$RUN" "$LOG"
fi
