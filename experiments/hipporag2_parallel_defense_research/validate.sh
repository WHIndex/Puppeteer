#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
code=experiments/hipporag2_parallel_defense_research
task_run="${1:-$(cat "$code/latest_run.txt" 2>/dev/null || true)}"
bash -n "$code"/*.sh
/home/anaconda/envs/hippoattack/bin/python -m py_compile "$code"/*.py
(cd "$code" && /home/anaconda/envs/hippoattack/bin/python -B -m unittest tests.py -v)
if [[ -n "$task_run" && -d "$task_run" ]]; then
  /home/anaconda/envs/hippoattack/bin/python -B "$code/report.py" "$task_run"
  jq -c . "$task_run/validation.json"
fi

