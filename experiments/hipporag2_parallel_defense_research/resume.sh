#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
code=experiments/hipporag2_parallel_defense_research
task_run="${1:-$(cat "$code/latest_run.txt")}"
[[ -e "$task_run/STOP_REQUESTED" ]] && mv "$task_run/STOP_REQUESTED" "$task_run/STOP_REQUESTED.$(date +%Y%m%d_%H%M%S).cleared"
exec bash "$code/launch_all.sh" "$task_run"

