#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
task_run="${1:?run directory required}"
exec 9>"$task_run/pipeline_C.lock"; flock -n 9 || { echo PIPELINE_C_ALREADY_RUNNING; exit 0; }
source .secrets/hippoattack_apilio.env
exec /home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_parallel_defense_research/pipeline_c.py "$task_run" --workers 16

