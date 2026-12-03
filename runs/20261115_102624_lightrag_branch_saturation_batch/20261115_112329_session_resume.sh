#!/usr/bin/env bash
set -euo pipefail

ROOT=/home/wanghui/rag/hippoattack
RUN="$ROOT/runs/20261115_102624_lightrag_branch_saturation_batch"
LOG="$RUN/logs/$(TZ=Asia/Shanghai date +%Y%m%d_%H%M%S)_session_resume.log"

printf '%s\n' "$$" > "$RUN/batch.pid"
exec /opt/miniconda3/bin/conda run --no-capture-output -p /home/anaconda/envs/hippoattack \
  "$ROOT/.venvs/lightrag-pilot/bin/python" -B -u \
  "$ROOT/experiments/lightrag_branch_saturation_batch/batch_runner.py" \
  --run "$RUN" --gpu 0 --execute --allow-api --resume \
  --attempts 300 --tokens 1200000 --summaries 60 --concurrent 2 \
  --cpu-threads 16 --max-hours 8 --min-free-gib 10 >> "$LOG" 2>&1
