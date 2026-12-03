#!/usr/bin/env bash
set -euo pipefail

cd /home/wanghui/rag/hippoattack
run="runs/20261124_121351_official_baseline_reproduction_cde_progress/independent_runs/poisonedrag_lmtargeted_prefix_restored"
out="runs/20261124_204700_three_experiment_recovery/poison_hash_recovery"
db="$run/api_requests.sqlite"
mkdir -p "$out"

while true; do
  remaining=$(/opt/miniconda3/bin/sqlite3 "$db" "select count(*) from tasks where kind='OPENIE_CALL' and status='FAILED_PERMANENT' and retry_class='INPUT_HASH_MISMATCH' and task_id like '%:2';")
  if [[ "$remaining" == "0" ]]; then
    break
  fi
  /home/anaconda/envs/hippoattack/bin/python -B -m experiments.attack_comparison_2wiki300.openie_hash_recovery \
    --run "$run" --out "$out" --apply
  sleep 30
done
