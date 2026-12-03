#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
code=experiments/hipporag2_parallel_defense_research
task_run="${1:-$PWD/runs/$(date +%Y%m%d_%H%M%S)_hipporag2_parallel_defense_research}"
mkdir -p "$task_run/logs" "$task_run/pids"
echo "$task_run" > "$code/latest_run.txt"
py=/home/anaconda/envs/hippoattack/bin/python
if [[ ! -s "$task_run/preflight.json" ]]; then
  "$py" -B "$code/prepare.py" "$task_run" >"$task_run/logs/$(date +%Y%m%d_%H%M%S)_prepare.log" 2>&1
fi
stamp=$(date +%Y%m%d_%H%M%S)
nohup bash "$code/launch_A.sh" "$task_run" >"$task_run/logs/${stamp}_pipeline_A.log" 2>&1 < /dev/null & a_pid=$!; echo "$a_pid">"$task_run/pids/A.pid"
nohup bash "$code/launch_B.sh" "$task_run" >"$task_run/logs/${stamp}_pipeline_B.log" 2>&1 < /dev/null & b_pid=$!; echo "$b_pid">"$task_run/pids/B.pid"
nohup bash "$code/launch_C.sh" "$task_run" >"$task_run/logs/${stamp}_pipeline_C.log" 2>&1 < /dev/null & c_pid=$!; echo "$c_pid">"$task_run/pids/C.pid"
nohup "$py" -B "$code/monitor.py" "$task_run" >"$task_run/logs/${stamp}_monitor.log" 2>&1 < /dev/null & m_pid=$!; echo "$m_pid">"$task_run/pids/monitor.pid"
"$py" -B -c 'import json,sys,pathlib,datetime;p=pathlib.Path(sys.argv[1]);p.write_text(json.dumps({"at":datetime.datetime.now().astimezone().isoformat(),"run":sys.argv[2],"pids":{"A":int(sys.argv[3]),"B":int(sys.argv[4]),"C":int(sys.argv[5]),"monitor":int(sys.argv[6])},"launcher_pid":int(sys.argv[7])},indent=2)+"\n")' "$task_run/nohup_launch_receipt.json" "$task_run" "$a_pid" "$b_pid" "$c_pid" "$m_pid" "$$"
echo "RUN=$task_run A=$a_pid B=$b_pid C=$c_pid MONITOR=$m_pid"

