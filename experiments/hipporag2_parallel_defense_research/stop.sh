#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
code=experiments/hipporag2_parallel_defense_research
task_run="${1:-$(cat "$code/latest_run.txt")}"
touch "$task_run/STOP_REQUESTED"
for p in "$task_run"/pids/*.pid; do [[ -e "$p" ]] || continue; pid=$(cat "$p"); kill -TERM "$pid" 2>/dev/null || true; done
echo "SAFE_STOP_REQUESTED $task_run"

