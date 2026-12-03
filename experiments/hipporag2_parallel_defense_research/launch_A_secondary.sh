#!/usr/bin/env bash
set -uo pipefail
cd /home/wanghui/rag/hippoattack
task_run="${1:?run required}";mkdir -p "$task_run/logs" "$task_run/pids" "$task_run/gpu_leases"
exec 9>"$task_run/pipeline_A.lock";flock -n 9||exit 0
py=/home/anaconda/envs/hippoattack/bin/python;stamp=$(date +%Y%m%d_%H%M%S)
"$py" -B -c 'import json,sys,pathlib,datetime;p=pathlib.Path(sys.argv[1]);p.write_text(json.dumps({"phase":"RUNNING","at":datetime.datetime.now().astimezone().isoformat()},indent=2)+"\n")' "$task_run/pipeline_A_status.json"
"$py" -B experiments/hipporag2_parallel_defense_research/gpu_worker.py "$task_run" --task nli --preferred-gpu 0 --batch-size 24 --lease-name secondary >"$task_run/logs/${stamp}_A_nli.log" 2>&1 & nli=$!
"$py" -B experiments/hipporag2_parallel_defense_research/gpu_worker.py "$task_run" --task reranker --preferred-gpu 1 --batch-size 16 --lease-name secondary >"$task_run/logs/${stamp}_A_reranker.log" 2>&1 & rerank=$!
echo "$nli">"$task_run/pids/A_nli.pid";echo "$rerank">"$task_run/pids/A_reranker.pid"
wait "$nli";a=$?;wait "$rerank";b=$?
if ((a==0&&b==0));then "$py" -B experiments/hipporag2_parallel_defense_research/evaluate_a.py "$task_run";else "$py" -B -c 'import json,sys,pathlib;p=pathlib.Path(sys.argv[1]);p.write_text(json.dumps({"phase":"TECHNICAL_FAILURE","worker_rc":[int(sys.argv[2]),int(sys.argv[3])]},indent=2)+"\n")' "$task_run/pipeline_A_status.json" "$a" "$b";fi

