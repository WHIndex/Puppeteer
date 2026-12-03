#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
export OMP_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 MKL_NUM_THREADS=16 NUMEXPR_NUM_THREADS=16 PYTHONDONTWRITEBYTECODE=1
set -a
source .secrets/hippoattack.env
set +a
run_dir=$(cat experiments/hipporag2_relation_contract_v15_1/current_run.txt)
stage=${1:-development}
log_file="$run_dir/logs/$(date +%Y%m%d_%H%M%S)_${stage}.log"
echo "$log_file"
exec /home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_relation_contract_v15_1/runner.py "$stage" > "$log_file" 2>&1
