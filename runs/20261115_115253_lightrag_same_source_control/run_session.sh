#!/usr/bin/env bash
set -euo pipefail
ROOT=/home/wanghui/rag/hippoattack
RUN="$ROOT/runs/20261115_115253_lightrag_same_source_control"
CODE="$ROOT/experiments/lightrag_same_source_control"
mkdir -p "$RUN/logs"
LOG="$RUN/logs/$(TZ=Asia/Shanghai date +%Y%m%d_%H%M%S)_N3_session.log"
EXTRA=()
[[ -f "$RUN/execution_started.json" ]] && EXTRA+=(--resume)
printf '%s\n' "$$" > "$RUN/batch.pid"
exec /opt/miniconda3/bin/conda run --no-capture-output -p /home/anaconda/envs/hippoattack \
  "$ROOT/.venvs/lightrag-pilot/bin/python" -B -u "$CODE/runner.py" \
  --run "$RUN" --gpu 1 --execute --allow-api "${EXTRA[@]}" >> "$LOG" 2>&1
