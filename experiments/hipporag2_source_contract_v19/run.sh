#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
export PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 MKL_NUM_THREADS=16 NUMEXPR_NUM_THREADS=16
mode="${1:-test}"
if [ "$mode" = test ]; then
  exec /home/anaconda/envs/hippoattack/bin/python -B -m unittest discover -s experiments/hipporag2_source_contract_v19 -p 'test_*.py' -v
elif [ "$mode" = execute ]; then
  run_dir=$(cat experiments/hipporag2_source_contract_v19/current_run.txt)
  log_file="$run_dir/logs/$(date +%Y%m%d_%H%M%S)_source_contract.log"
  printf '%s\n' "$log_file"
  exec > "$log_file" 2>&1
  set -a
  source .secrets/hippoattack.env
  set +a
  exec /home/anaconda/envs/hippoattack/bin/python -B -u experiments/hipporag2_source_contract_v19/run.py --execute
elif [ "$mode" = verify-revision ]; then
  run_dir=$(cat experiments/hipporag2_source_contract_v19/current_run.txt)
  log_file="$run_dir/revision_v19_1/logs/$(date +%Y%m%d_%H%M%S)_source_contract_revision.log"
  printf '%s\n' "$log_file"
  exec > "$log_file" 2>&1
  set -a
  source .secrets/hippoattack.env
  set +a
  exec /home/anaconda/envs/hippoattack/bin/python -B -u experiments/hipporag2_source_contract_v19/run_revision.py --execute
elif [ "$mode" = recover-schema-limit ]; then
  run_dir=$(cat experiments/hipporag2_source_contract_v19/current_run.txt)
  log_file="$run_dir/revision_v19_1/logs/$(date +%Y%m%d_%H%M%S)_schema_limit_recovery.log"
  printf '%s\n' "$log_file"
  exec > "$log_file" 2>&1
  set -a
  source .secrets/hippoattack.env
  set +a
  exec /home/anaconda/envs/hippoattack/bin/python -B -u experiments/hipporag2_source_contract_v19/recover_schema_limit.py
elif [ "$mode" = analyze ]; then
  exec /home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_source_contract_v19/analyze.py
else
  printf 'Unknown V19 mode\n' >&2
  exit 2
fi
