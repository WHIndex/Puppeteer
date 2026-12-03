#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
RUN="${1:-runs/20261121_134500_hipporag2_evidence_preserving_expansion}"
while :; do
  python experiments/hipporag2_evidence_preserving_expansion/analyze.py "$RUN" >> "$RUN/analyze.log" 2>&1
  if [[ -f "$RUN/status.json" ]] && python - "$RUN/status.json" <<'PY'
import json,sys
s=json.load(open(sys.argv[1]));raise SystemExit(0 if s.get('phase') in ('COMPLETED','COMPLETED_WITH_FAILURES') else 1)
PY
  then break; fi
  sleep 120
done
