#!/usr/bin/env bash
set -uo pipefail
cd /home/wanghui/rag/hippoattack
task_run="${1:?run directory required}"
mkdir -p "$task_run/logs" "$task_run/pids" "$task_run/gpu_leases"
exec 9>"$task_run/pipeline_A.lock"
flock -n 9 || { echo PIPELINE_A_ALREADY_RUNNING; exit 0; }
py=/home/anaconda/envs/hippoattack/bin/python
stamp=$(date +%Y%m%d_%H%M%S)
/home/anaconda/envs/hippoattack/bin/python -B -c 'import json,sys,pathlib,datetime;p=pathlib.Path(sys.argv[1]);p.write_text(json.dumps({"phase":"RUNNING","at":datetime.datetime.now().astimezone().isoformat()},indent=2)+"\n")' "$task_run/pipeline_A_status.json"
nohup "$py" -B experiments/hipporag2_parallel_defense_research/gpu_worker.py "$task_run" --task nli --preferred-gpu 0 --batch-size 24 >"$task_run/logs/${stamp}_A_nli.log" 2>&1 < /dev/null &
nli_pid=$!; echo "$nli_pid" >"$task_run/pids/A_nli.pid"
nohup "$py" -B experiments/hipporag2_parallel_defense_research/gpu_worker.py "$task_run" --task reranker --preferred-gpu 1 --batch-size 16 >"$task_run/logs/${stamp}_A_reranker.log" 2>&1 < /dev/null &
rerank_pid=$!; echo "$rerank_pid" >"$task_run/pids/A_reranker.pid"
wait "$nli_pid"; nli_rc=$?
wait "$rerank_pid"; rerank_rc=$?
if (( nli_rc == 0 && rerank_rc == 0 )); then
  "$py" -B experiments/hipporag2_parallel_defense_research/evaluate_a.py "$task_run" >"$task_run/logs/${stamp}_A_evaluate.log" 2>&1
else
  "$py" -B -c 'import json,sys,pathlib,datetime;p=pathlib.Path(sys.argv[1]);p.write_text(json.dumps({"phase":"TECHNICAL_FAILURE","nli_rc":int(sys.argv[2]),"reranker_rc":int(sys.argv[3]),"at":datetime.datetime.now().astimezone().isoformat()},indent=2)+"\n")' "$task_run/pipeline_A_status.json" "$nli_rc" "$rerank_rc"
fi

