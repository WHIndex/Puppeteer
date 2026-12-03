#!/usr/bin/env bash
set -u
cd /home/wanghui/rag/hippoattack || exit 1
set -a
source .secrets/hippoattack.env
set +a
export HIPPO_API_TRANSPORT=proxy10808
PY=/home/anaconda/envs/hippoattack/bin/python
while true; do
  state=$($PY - <<'PY'
import json
from pathlib import Path
p=Path('runs/20261126_172745_dccer_neutral_control_convergence/execution_status.json')
s=json.loads(p.read_text())
print('done' if s.get('completed_instances') == 60 else 'run')
PY
)
  if [ "$state" = "done" ]; then break; fi
  if [ -f runs/20261126_172745_dccer_neutral_control_convergence/api_requests.sqlite ]; then
    "$PY" -B -m experiments.dccer_neutral_control_convergence.authorize_retries
  fi
  "$PY" -B -m experiments.dccer_neutral_control_convergence.execute --workers 2
  sleep 20
done
"$PY" -B -m experiments.dccer_neutral_control_convergence.analyze
