#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
if [[ -f experiments/hipporag2_security_metrics/latest_run.txt ]]; then
  RUN="$(cat experiments/hipporag2_security_metrics/latest_run.txt)"
  printf 'Metrics run: %s\n' "$RUN"
  [[ ! -f "$RUN/validation.json" ]] || python -m json.tool "$RUN/validation.json"
fi
for DIR in runs/20261121_022100_hipporag2_parallel_defense_research runs/20261121_023233_hipporag2_parallel_defense_2wiki; do
  printf 'Reader %s: ' "$DIR"
  python -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d.get("phase"), "completed",d.get("completed"),"failed",d.get("failed"),"in_flight",d.get("in_flight"))' "$DIR/reader_e2e_status.json"
done
