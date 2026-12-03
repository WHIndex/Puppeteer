#!/usr/bin/env bash
# Start one resource-gated stage in the background, with duplicate protection.
set -euo pipefail
ROOT=/home/wanghui/rag/hippoattack
CODE="$ROOT/experiments/hipporag2_hotpot_full_generalization"
set -a
source "$ROOT/.secrets/hippoattack.env"
set +a
RUN="${1:?run directory required}"
STAGE="${2:?stage required}"
shift 2
RUN="$(realpath -m "$RUN")"
mkdir -p "$RUN/logs" "$RUN/pids"
PIDFILE="$RUN/pids/controller_${STAGE}.pid"
if [[ -s "$PIDFILE" ]]; then
  old_pid=$(cat "$PIDFILE")
  if kill -0 "$old_pid" 2>/dev/null; then echo "already running stage=$STAGE pid=$old_pid"; exit 3; fi
fi
LOG="$RUN/logs/controller_${STAGE}.log"
nohup bash "$CODE/run_gpu_stage.sh" "$RUN" "$STAGE" "$@" >"$LOG" 2>&1 < /dev/null &
pid=$!
echo "$pid" > "$PIDFILE"
printf 'pid=%s stage=%s log=%s\n' "$pid" "$STAGE" "$LOG"

