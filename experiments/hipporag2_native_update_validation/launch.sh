#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
set -a
source .secrets/hippoattack.env
set +a
export CUDA_VISIBLE_DEVICES=0
export OMP_NUM_THREADS=16 MKL_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 NUMEXPR_NUM_THREADS=16
export HF_HOME=/home/wanghui/rag/hippoattack/data/hf_cache
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TOKENIZERS_PARALLELISM=false
exec /home/anaconda/envs/hippoattack/bin/python -B -u experiments/hipporag2_native_update_validation/run_native.py --run runs/20261115_214240_hipporag2_native_update_validation
