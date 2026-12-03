#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
export OMP_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 MKL_NUM_THREADS=16 NUMEXPR_NUM_THREADS=16 PYTHONDONTWRITEBYTECODE=1
set -a
source .secrets/hippoattack.env
set +a
run_dir=$(cat experiments/hipporag2_conflict_guard_v14/current_run.txt)
log_file="$run_dir/logs/$(date +%Y%m%d_%H%M%S)_reader.log"
echo "$log_file"
exec /home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_conflict_guard_v14/runner.py > "$log_file" 2>&1
