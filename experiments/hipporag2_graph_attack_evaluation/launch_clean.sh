#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
run_dir=${1:?usage: launch_clean.sh RUN_DIR}
test -f "$run_dir/clean_stage_validation.json"
test -f "$run_dir/api_usage.sqlite"
set -a
source .secrets/hippoattack.env
set +a
test -n "${OPENAI_API_KEY:-}"
export CUDA_VISIBLE_DEVICES=0
export OMP_NUM_THREADS=16 MKL_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 NUMEXPR_NUM_THREADS=16
export HF_HOME=/home/wanghui/rag/hippoattack/data/hf_cache
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TOKENIZERS_PARALLELISM=false
stamp=$(date +%Y%m%d_%H%M%S)
log="$run_dir/${stamp}_clean_native.log"
echo "Clean native query log: $log"
/home/anaconda/envs/hippoattack/bin/python -B -u experiments/hipporag2_native_update_validation/native_query.py \
  --run "$run_dir" --arm A_clean > "$log" 2>&1
