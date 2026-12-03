#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
run_dir=${1:?usage: launch_confirmation.sh RUN_DIR}
test -f "$run_dir/confirmation_update_freeze_manifest.json"
set -a
source .secrets/hippoattack.env
set +a
test -n "${OPENAI_API_KEY:-}"
stamp=$(date +%Y%m%d_%H%M%S)
log="$run_dir/${stamp}_confirmation_queue.log"
echo "Confirmation native log: $log"
export OMP_NUM_THREADS=16 MKL_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 NUMEXPR_NUM_THREADS=16
/home/anaconda/envs/hippoattack/bin/python -B -u experiments/hipporag2_graph_attack_evaluation/execute_confirmation.py \
  --run "$run_dir" > "$log" 2>&1
