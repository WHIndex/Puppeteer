#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
export OMP_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 MKL_NUM_THREADS=16 NUMEXPR_NUM_THREADS=16
export PYTHONDONTWRITEBYTECODE=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
exec /home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_security_benchmark_v12/cli.py qualifications "$@"
