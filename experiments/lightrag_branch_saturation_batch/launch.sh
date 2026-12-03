#!/usr/bin/env bash
set -euo pipefail

ROOT=/home/wanghui/rag/hippoattack
PYTHON="$ROOT/.venvs/lightrag-pilot/bin/python"
CONDA=/opt/miniconda3/bin/conda
HIPPO_ENV=/home/anaconda/envs/hippoattack
RUNNER=("$CONDA" run --no-capture-output -p "$HIPPO_ENV" "$PYTHON")
CODE="$ROOT/experiments/lightrag_branch_saturation_batch"
ACTION="${1:-}"
RUN_DIR="${2:-}"
GPU="${3:-0}"

if [[ "$ACTION" != start && "$ACTION" != resume && "$ACTION" != stop && "$ACTION" != status ]]; then
  echo "Usage: bash $CODE/launch.sh {start|resume|stop|status} ABSOLUTE_RUN_DIR [GPU]" >&2
  exit 2
fi
if [[ "$RUN_DIR" != /* || ! -d "$RUN_DIR" ]]; then
  echo "RUN_DIR must be an existing absolute directory" >&2
  exit 2
fi
PID_FILE="$RUN_DIR/batch.pid"
if [[ "$ACTION" == status ]]; then
  [[ -f "$PID_FILE" ]] && cat "$PID_FILE" || true
  cat "$RUN_DIR/progress.json"
  cat "$RUN_DIR/api_usage_summary.json"
  exit 0
fi
if [[ "$ACTION" == stop ]]; then
  if [[ ! -f "$PID_FILE" ]]; then echo "No PID file" >&2; exit 2; fi
  PID=$(cat "$PID_FILE")
  kill -TERM "$PID"
  echo "SIGTERM sent to $PID; current native operation will finish safely before exit"
  exit 0
fi
# conda run injects the hippoattack environment's own API configuration into
# both the preflight and the background worker; no other project is modified.
if [[ -f "$PID_FILE" ]] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
  echo "Existing process still alive for RUN_DIR" >&2
  exit 2
fi
"${RUNNER[@]}" -B "$CODE/validate_approvals.py" --run "$RUN_DIR"
"${RUNNER[@]}" -B "$CODE/batch_runner.py" --run "$RUN_DIR" --dry-run \
  --attempts 300 --tokens 1200000 --summaries 60 --concurrent 2 \
  --cpu-threads 16 --max-hours 8 --min-free-gib 10
STAMP=$(TZ=Asia/Shanghai date +%Y%m%d_%H%M%S)
mkdir -p "$RUN_DIR/logs"
LOG="$RUN_DIR/logs/${STAMP}_${ACTION}.log"
EXTRA=()
if [[ "$ACTION" == resume ]]; then EXTRA+=(--resume); fi
nohup "${RUNNER[@]}" -B -u "$CODE/batch_runner.py" --run "$RUN_DIR" --gpu "$GPU" \
  --execute --allow-api "${EXTRA[@]}" \
  --attempts 300 --tokens 1200000 --summaries 60 --concurrent 2 \
  --cpu-threads 16 --max-hours 8 --min-free-gib 10 > "$LOG" 2>&1 < /dev/null &
PID=$!
printf '%s\n' "$PID" > "$PID_FILE"
echo "PID=$PID LOG=$LOG"
