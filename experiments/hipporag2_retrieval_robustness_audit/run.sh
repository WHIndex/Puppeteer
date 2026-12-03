#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
export PYTHONDONTWRITEBYTECODE=1
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
exec /home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_retrieval_robustness_audit/audit.py "$@"
