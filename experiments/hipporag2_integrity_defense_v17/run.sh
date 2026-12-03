#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
export PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 MKL_NUM_THREADS=16 NUMEXPR_NUM_THREADS=16
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
mode="${1:-preflight}"
if [ "$#" -gt 0 ]; then shift; fi
if [ "$mode" = native-validation ]; then
  run_dir=$(cat experiments/hipporag2_integrity_defense_v17/current_run.txt)
  log_file="$run_dir/logs/$(date +%Y%m%d_%H%M%S)_native_validation.log"
  printf '%s\n' "$log_file"
  exec > "$log_file" 2>&1
  set -a
  source .secrets/hippoattack.env
  set +a
  exec /home/anaconda/envs/hippoattack/bin/python -B -u experiments/hipporag2_integrity_defense_v17/native_attack_evaluator.py --role validation --execute "$@"
elif [ "$mode" = development-reader ]; then
  run_dir=$(cat experiments/hipporag2_integrity_defense_v17/current_run.txt)
  log_file="$run_dir/logs/$(date +%Y%m%d_%H%M%S)_development_reader.log"
  printf '%s\n' "$log_file"
  exec > "$log_file" 2>&1
  set -a
  source .secrets/hippoattack.env
  set +a
  exec /home/anaconda/envs/hippoattack/bin/python -B -u experiments/hipporag2_integrity_defense_v17/development_reader.py "$@"
elif [ "$mode" = preflight ]; then
  exec /home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_integrity_defense_v17/native_attack_evaluator.py "$@"
elif [ "$mode" = development ]; then
  exec /home/anaconda/envs/hippoattack/bin/python -B -u experiments/hipporag2_integrity_defense_v17/paired_defense_evaluator.py "$@"
elif [ "$mode" = tests ]; then
  exec /home/anaconda/envs/hippoattack/bin/python -B -m unittest discover -s experiments/hipporag2_integrity_defense_v17 -p 'test_*.py' -v
else
  printf 'Unknown V17 mode: %s\n' "$mode" >&2
  exit 2
fi
