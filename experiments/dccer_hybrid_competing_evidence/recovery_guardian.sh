#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
validation=runs/20261128_165726_dccer_hybrid_competing_evidence/e2e_recovery/recovery_validation.json
while true; do
  if [[ -f "$validation" ]]; then
    status=$(/home/anaconda/envs/hippoattack/bin/python -c 'import json,sys;print(json.load(open(sys.argv[1])).get("status",""))' "$validation")
    if [[ "$status" == "COMPLETED" || "$status" == BLOCKED* ]]; then exit 0; fi
  fi
  if ! pgrep -f 'experiments.dccer_hybrid_competing_evidence.recovery_controller.*/20261128_165726_dccer_hybrid_competing_evidence' >/dev/null; then
    exec /home/wanghui/rag/hippoattack/experiments/dccer_hybrid_competing_evidence/recovery_service.sh
  fi
  sleep 30
done
