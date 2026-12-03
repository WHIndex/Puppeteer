#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
run_dir=${1:?usage: launch_native.sh RUN_DIR}
test -f "$run_dir/native_update_freeze_manifest.json"
test -f "$run_dir/peak_probe.json"
set -a
source .secrets/hippoattack.env
set +a
test -n "${OPENAI_API_KEY:-}"
stamp=$(date +%Y%m%d_%H%M%S)
log="$run_dir/${stamp}_native_queue.log"
echo "Native queue log: $log"
export OMP_NUM_THREADS=16 MKL_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 NUMEXPR_NUM_THREADS=16
/home/anaconda/envs/hippoattack/bin/python -B -u experiments/hipporag2_graph_attack_evaluation/execute_queue.py \
  --run "$run_dir" > "$log" 2>&1
