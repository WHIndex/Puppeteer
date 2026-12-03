#!/usr/bin/env bash
# Freeze provisional targets only after both reduced-corpus Clean Graph runs finish.
set -euo pipefail
umask 077
cd /home/wanghui/rag/hippoattack
run_dir=$(realpath "${1:?branch run}")
case "$run_dir" in
  /home/wanghui/rag/hippoattack/runs/*_skip9_two_dataset_generalization) ;;
  *) exit 64 ;;
esac
stamp=$(date +%Y%m%d_%H%M%S)
log="$run_dir/${stamp}_skip9_wait_and_freeze.log"
exec >>"$log" 2>&1
echo "WAIT_FREEZE_START at=$(date -Is) log=$log"
python_bin=/home/anaconda/envs/hippoattack/bin/python
while true; do
  if [[ -e "$run_dir/STOP_REQUESTED" ]]; then
    echo "SAFE_PAUSE at=$(date -Is)"
    exit 2
  fi
  ready=$("$python_bin" -B - "$run_dir" <<'PY'
import json,sys
from pathlib import Path
r=Path(sys.argv[1]);v=json.loads((r/"validation.json").read_text())
ok=True
for ds in ("2wiki","musique"):
    expected=v["datasets"][ds]["questions"]
    directory=r/"native_clean_results"/"clean"/ds/"Graph"
    files=list(directory.glob("*.json"))
    status=r/f"clean_status_clean_{ds}.json"
    phase=json.loads(status.read_text()).get("phase") if status.exists() else "NOT_STARTED"
    print(f"CHECK {ds} phase={phase} completed={len(files)} expected={expected}",file=sys.stderr)
    ok &= phase=="PAUSED_AFTER_QA" and len(files)==expected
print("READY" if ok else "WAIT")
PY
)
  if [[ "$ready" == READY ]]; then
    echo "BOTH_CLEAN_GRAPH_COMPLETE at=$(date -Is)"
    "$python_bin" -B experiments/hipporag2_two_dataset_generalization/freeze_clean_targets.py "$run_dir"
    echo "PROVISIONAL_FREEZE_DONE at=$(date -Is)"
    exit 0
  fi
  for ds in 2wiki musique; do
    if [[ "$ds" == musique ]]; then
      service="hippoattack-skip9-resume-musique-20261120.service"
    else
      service="hippoattack-skip9-resume-2wiki-20261120.service"
    fi
    if systemctl --user is-failed --quiet "$service"; then
      echo "BLOCKED_CLEAN_SERVICE_FAILED dataset=$ds at=$(date -Is)"
      exit 2
    fi
  done
  sleep 60
done
