#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
task_run="${1:?run required}";workers="${2:-32}"
exec 9>"$task_run/reader_e2e.lock";flock -n 9||{ echo READER_E2E_ALREADY_RUNNING;exit 0;}
source .secrets/hippoattack_apilio.env
exec /home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_parallel_defense_research/reader_e2e.py "$task_run" --workers "$workers"
