#!/usr/bin/env bash
set -euo pipefail
OUT="$(realpath -m "${1:?output directory required}")"
echo "output=$OUT"
if [[ -s "$OUT/pids/eval_v1_1.pid" ]];then
  pid=$(cat "$OUT/pids/eval_v1_1.pid")
  if kill -0 "$pid" 2>/dev/null;then echo "eval_process=RUNNING pid=$pid";else echo "eval_process=NOT_RUNNING last_pid=$pid";fi
else echo "eval_process=NO_PID_FILE";fi
if [[ -s "$OUT/execution_status.json" ]];then cat "$OUT/execution_status.json";else echo "execution_status=NOT_CREATED";fi
if [[ -s "$OUT/validation.json" ]];then cat "$OUT/validation.json";else echo "validation=NOT_CREATED";fi
if [[ -s "$OUT/hotpotqa_monitor.json" ]];then
  /home/anaconda/envs/hippoattack/bin/python -c 'import json,sys;x=json.load(open(sys.argv[1]));print("hotpot_completed=%s/6000 newest=%s"%(x.get("completed_condition_retriever_instances"),x.get("newest_checkpoint_at")))' "$OUT/hotpotqa_monitor.json"
fi
if [[ -s "$OUT/logs/eval_v1_1.log" ]];then tail -n 20 "$OUT/logs/eval_v1_1.log";fi
