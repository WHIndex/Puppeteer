#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
code=experiments/hipporag2_parallel_defense_research;py=/home/anaconda/envs/hippoattack/bin/python
task_run="${1:-$PWD/runs/$(date +%Y%m%d_%H%M%S)_hipporag2_parallel_defense_2wiki}"
mkdir -p "$task_run/logs" "$task_run/pids";echo "$task_run">"$code/latest_2wiki_run.txt"
[[ -s "$task_run/preflight.json" ]]||"$py" -B "$code/prepare_2wiki.py" "$task_run">"$task_run/logs/$(date +%Y%m%d_%H%M%S)_prepare.log" 2>&1
bash "$code/launch_A_secondary.sh" "$task_run">"$task_run/logs/A.log" 2>&1 & a=$!;echo "$a">"$task_run/pids/A.pid"
bash "$code/launch_B.sh" "$task_run">"$task_run/logs/B.log" 2>&1 & b=$!;echo "$b">"$task_run/pids/B.pid"
bash -c 'source .secrets/hippoattack_apilio.env; exec /home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_parallel_defense_research/pipeline_c_2wiki.py "$1" --workers 32' _ "$task_run">"$task_run/logs/C.log" 2>&1 & c=$!;echo "$c">"$task_run/pids/C.pid"
"$py" -B "$code/monitor.py" "$task_run">"$task_run/logs/monitor.log" 2>&1 & m=$!;echo "$m">"$task_run/pids/monitor.pid"
wait "$a";wait "$b";wait "$c";wait "$m"||true
"$py" -B "$code/report.py" "$task_run"

