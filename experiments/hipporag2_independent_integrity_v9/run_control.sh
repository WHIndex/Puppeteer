#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
export OMP_NUM_THREADS=16 MKL_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 NUMEXPR_NUM_THREADS=16 PYTHONDONTWRITEBYTECODE=1
set -a
source .secrets/hippoattack.env
set +a
exec /home/anaconda/envs/hippoattack/bin/python -B -u experiments/hipporag2_independent_integrity_v9/relevance_control.py --run "${1:?run}"
