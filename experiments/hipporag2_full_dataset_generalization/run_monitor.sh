#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
run="$PWD/runs/20261120_105508_hipporag2_full_dataset_generalization"
mkdir -p "$run/logs"
exec 9>"$run/monitor.lock"
if ! flock -n 9; then echo 'MONITOR_ALREADY_RUNNING' >&2; exit 3; fi
log="$run/logs/$(date +%Y%m%d_%H%M%S)_monitor.log"
exec >>"$log" 2>&1
export PYTHONUNBUFFERED=1
echo "MONITOR_LOG $log"
exec /home/anaconda/envs/hippoattack/bin/python -B \
  experiments/hipporag2_full_dataset_generalization/monitor.py "$run"
