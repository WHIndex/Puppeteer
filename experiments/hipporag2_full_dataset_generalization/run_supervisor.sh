#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
run="$PWD/runs/20261120_105508_hipporag2_full_dataset_generalization"
log="$run/logs/$(date +%Y%m%d_%H%M%S)_bounded_supervisor.log"
exec >>"$log" 2>&1
echo "SUPERVISOR_LOG $log"
while [[ ! -e "$run/STOP_REQUESTED" ]]; do
  /home/anaconda/envs/hippoattack/bin/python -B \
    experiments/hipporag2_full_dataset_generalization/supervise.py || true
  if [[ -f "$run/validation.json" ]] && \
     /home/anaconda/envs/hippoattack/bin/python -B -c \
       'import json,sys;sys.exit(0 if json.load(open(sys.argv[1])).get("status")=="FULL_NATIVE_EVALUATION_FINISHED" else 1)' \
       "$run/validation.json"; then
    break
  fi
  sleep 120
done
echo "SUPERVISOR_FINISHED $(date --iso-8601=seconds)"
