#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
run_dir=${1:?pass frozen run directory}
run_dir=$(realpath "$run_dir")
dataset=${2:?pass musique or 2wiki}
gpu=${3:?pass GPU index}
if [[ "$dataset" != musique && "$dataset" != 2wiki ]]; then echo 'Invalid dataset' >&2; exit 2; fi
pidfile="$run_dir/clean_pipeline_${dataset}.pid"
if [[ -f "$pidfile" ]]; then
  prior_pid=$(cat "$pidfile")
  if [[ "$prior_pid" =~ ^[0-9]+$ ]] && [[ -r "/proc/$prior_pid/cmdline" ]]; then
    prior_command=$(tr '\0' ' ' < "/proc/$prior_pid/cmdline")
    if [[ "$prior_command" == *run_clean_pipeline.sh* && "$prior_command" == *"$dataset"* ]]; then
      echo "Pipeline already active: PID=$prior_pid dataset=$dataset" >&2
      exit 2
    fi
  fi
fi
stamp=$(date +%Y%m%d_%H%M%S)
log="$run_dir/${stamp}_${dataset}_clean_pipeline_nohup.log"
nohup bash experiments/hipporag2_two_dataset_generalization/run_clean_pipeline.sh "$run_dir" "$dataset" "$gpu" > "$log" 2>&1 < /dev/null &
pid=$!
printf '%s\n' "$pid" > "$pidfile"
printf 'PID=%s\nLOG=%s\n' "$pid" "$log"
