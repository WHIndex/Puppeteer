#!/usr/bin/env bash
set -u
cd /home/wanghui/rag/hippoattack || exit 1
set -a
source .secrets/hippoattack.env
set +a
export HIPPO_API_TRANSPORT=proxy10808
PY=/home/anaconda/envs/hippoattack/bin/python
RUN=runs/20261126_155530_dccer_single_factor_mechanism

while true; do
  "$PY" - <<'PY'
import json,sqlite3,time,sys
from pathlib import Path
r=Path('runs/20261126_155530_dccer_single_factor_mechanism')
s=json.loads((r/'execution_status.json').read_text())
if s.get('completed_new')==s.get('expected_new')==120:sys.exit(0)
d=sqlite3.connect(r/'api_requests.sqlite')
# A separately launched executor is active if its durable INTENT is younger
# than six minutes. Wait instead of submitting the same hash.
fresh=0
for started, in d.execute("select intent_at from attempts where status='INTENT'"):
 try:
  from datetime import datetime
  fresh += (time.time()-datetime.fromisoformat(started).timestamp())<360
 except Exception:fresh+=1
d.close();sys.exit(10 if fresh else 20)
PY
  state=$?
  if [ "$state" -eq 0 ]; then break; fi
  if [ "$state" -eq 10 ]; then sleep 60; continue; fi
  "$PY" -B -m experiments.dccer_single_factor_mechanism.authorize_retries
  "$PY" -B -m experiments.dccer_single_factor_mechanism.execute --workers 2
  sleep 20
done

if [ -f experiments/dccer_single_factor_mechanism/analyze.py ]; then
  "$PY" -B -m experiments.dccer_single_factor_mechanism.analyze
fi
