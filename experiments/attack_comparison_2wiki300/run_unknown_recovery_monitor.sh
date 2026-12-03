#!/usr/bin/env bash
set -euo pipefail
ROOT=/home/wanghui/rag/hippoattack
RUN="$(realpath -m "${1:?run directory required}")"
OUT="$(realpath -m "${2:?output directory required}")"
cd "$ROOT"

while true; do
  /home/anaconda/envs/hippoattack/bin/python -B -m \
    experiments.attack_comparison_2wiki300.unknown_recovery \
    --run "$RUN" --out "$OUT"
  active=$(/home/anaconda/envs/hippoattack/bin/sqlite3 "$RUN/api_requests.sqlite" \
    "SELECT count(*) FROM tasks WHERE task_id IN (SELECT task_id FROM attempts WHERE attempt_id<=209 AND status='UNKNOWN') AND status IN ('PENDING','RUNNING');")
  if (( active == 0 )); then
    break
  fi
  sleep 60
done
