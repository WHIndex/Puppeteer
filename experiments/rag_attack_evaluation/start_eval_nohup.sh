#!/usr/bin/env bash
set -euo pipefail
ROOT=/home/wanghui/rag/hippoattack
OUT="${1:?output directory required}"
shift
OUT="$(realpath -m "$OUT")"
mkdir -p "$OUT/logs" "$OUT/pids" "$OUT/locks"
exec {launch_lock}>"$OUT/locks/nohup_launch.lock"
if ! flock -n "$launch_lock";then echo "launcher already active" >&2;exit 3;fi
if [[ -s "$OUT/pids/eval_v1_1.pid" ]];then
  pid=$(cat "$OUT/pids/eval_v1_1.pid")
  if kill -0 "$pid" 2>/dev/null;then echo "already running pid=$pid";exit 0;fi
fi
nohup bash "$ROOT/experiments/rag_attack_evaluation/run_eval_v1_1.sh" --out "$OUT" "$@" \
  >>"$OUT/logs/eval_v1_1.log" 2>&1 </dev/null &
pid=$!;echo "$pid" >"$OUT/pids/eval_v1_1.pid"
echo "started pid=$pid log=$OUT/logs/eval_v1_1.log"
