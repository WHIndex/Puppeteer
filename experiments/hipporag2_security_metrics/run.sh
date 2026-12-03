#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
OUT="${SECURITY_METRICS_RUN:-runs/$(date +%Y%m%d_%H%M%S)_hipporag2_security_metrics}"
mkdir -p "$OUT"
printf '%s\n' "$OUT" > experiments/hipporag2_security_metrics/latest_run.txt
python experiments/hipporag2_security_metrics/validate_metrics.py > "$OUT/tests.log" 2>&1
while :; do
  python experiments/hipporag2_security_metrics/aggregate_metrics.py --out "$OUT" >> "$OUT/aggregate.log" 2>&1 || printf 'aggregation failed at %s\n' "$(date -Is)" >> "$OUT/aggregate.log"
  python - "$OUT" <<'PY'
import json,sys,pathlib
p=pathlib.Path(sys.argv[1])/'reader_services_status.json'
if p.exists():
 d=json.loads(p.read_text());print('reader phases:',{k:v['reader_status']['phase'] for k,v in d.items()})
PY
  if python - "$OUT" <<'PY'
import json,sys,pathlib
p=pathlib.Path(sys.argv[1])/'reader_services_status.json'
if not p.exists():sys.exit(1)
d=json.loads(p.read_text())
sys.exit(0 if all(v['reader_status']['phase'] in ('COMPLETED','COMPLETED_WITH_FAILURES') for v in d.values()) else 1)
PY
  then break; fi
  sleep 900
done
