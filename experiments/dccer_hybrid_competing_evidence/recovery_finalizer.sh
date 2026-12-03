#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
target=runs/20261128_165726_dccer_hybrid_competing_evidence/e2e_recovery/recovery_validation.json
while true; do
  if [[ -f "$target" ]]; then
    status=$(/home/anaconda/envs/hippoattack/bin/python -c 'import json,sys;print(json.load(open(sys.argv[1])).get("status",""))' "$target")
    if [[ "$status" == "COMPLETED" ]]; then
      exec /home/anaconda/envs/hippoattack/bin/python -u -m experiments.dccer_hybrid_competing_evidence.recovery_final_analysis
    fi
    if [[ "$status" == BLOCKED* ]]; then exit 0; fi
  fi
  sleep 30
done
