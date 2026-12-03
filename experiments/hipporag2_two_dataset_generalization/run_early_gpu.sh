#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
export PYTHONUNBUFFERED=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
export OMP_NUM_THREADS=16 MKL_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 NUMEXPR_NUM_THREADS=16
exec /home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_two_dataset_generalization/early_gpu_embeddings.py "$@"
