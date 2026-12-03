#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
task_run="${1:?run directory required}"
exec 9>"$task_run/pipeline_B.lock"; flock -n 9 || { echo PIPELINE_B_ALREADY_RUNNING; exit 0; }
exec /home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_parallel_defense_research/pipeline_b.py "$task_run"

