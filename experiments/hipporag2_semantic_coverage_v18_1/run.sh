#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
export PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 MKL_NUM_THREADS=16 NUMEXPR_NUM_THREADS=16
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
mode="${1:-test}"
if [ "$mode" = test ]; then
  exec /home/anaconda/envs/hippoattack/bin/python -B -m unittest discover -s experiments/hipporag2_semantic_coverage_v18_1 -p 'test_*.py' -v
elif [ "$mode" = execute ]; then
  run_dir=$(cat experiments/hipporag2_semantic_coverage_v18_1/current_run.txt)
  log_file="$run_dir/logs/$(date +%Y%m%d_%H%M%S)_semantic_development.log"
  printf '%s\n' "$log_file"
  exec > "$log_file" 2>&1
  set -a
  source .secrets/hippoattack.env
  set +a
  exec /home/anaconda/envs/hippoattack/bin/python -B -u experiments/hipporag2_semantic_coverage_v18_1/pipeline.py --execute
elif [ "$mode" = execute-advisory-diagnostic ]; then
  exec bash experiments/hipporag2_semantic_coverage_v18_2/run.sh execute
elif [ "$mode" = analyze ]; then
  exec /home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_semantic_coverage_v18_1/analyze.py
else
  printf 'Unknown V18 mode\n' >&2
  exit 2
fi
