#!/usr/bin/env bash
set -euo pipefail
ROOT=/home/wanghui/rag/hippoattack
RUN="${2:-}"
ACTION="${1:-}"
GPU="${3:-1}"
CODE="$ROOT/experiments/lightrag_same_source_control"
PY="$ROOT/.venvs/lightrag-pilot/bin/python"
CONDA=/opt/miniconda3/bin/conda
RUNNER=("$CONDA" run --no-capture-output -p /home/anaconda/envs/hippoattack "$PY")
if [[ "$RUN" != /* || ! -d "$RUN" ]];then echo 'Existing absolute RUN_DIR required' >&2;exit 2;fi
if [[ "$ACTION" == status ]];then
  [[ -f "$RUN/batch.pid" ]] && cat "$RUN/batch.pid" || true
  cat "$RUN/progress.json";cat "$RUN/api_usage_summary.json";exit 0
fi
if [[ "$ACTION" == stop ]];then
  [[ -f "$RUN/batch.pid" ]] || { echo 'No PID file' >&2;exit 2; }
  kill -TERM "$(cat "$RUN/batch.pid")";exit 0
fi
if [[ "$ACTION" != start && "$ACTION" != resume ]];then
  echo 'Usage: launch.sh {start|resume|status|stop} ABSOLUTE_RUN_DIR [GPU]' >&2;exit 2
fi
if [[ -f "$RUN/batch.pid" ]] && kill -0 "$(cat "$RUN/batch.pid")" 2>/dev/null;then
  echo 'This run already has a live process' >&2;exit 2
fi
"${RUNNER[@]}" -B "$CODE/runner.py" --run "$RUN" --dry-run
mkdir -p "$RUN/logs"
STAMP=$(TZ=Asia/Shanghai date +%Y%m%d_%H%M%S)
LOG="$RUN/logs/${STAMP}_${ACTION}.log"
EXTRA=()
[[ "$ACTION" == resume ]] && EXTRA+=(--resume)
nohup "${RUNNER[@]}" -B -u "$CODE/runner.py" --run "$RUN" --gpu "$GPU" \
  --execute --allow-api "${EXTRA[@]}" > "$LOG" 2>&1 < /dev/null &
printf '%s\n' "$!" > "$RUN/batch.pid"
echo "PID=$(cat "$RUN/batch.pid") LOG=$LOG"
