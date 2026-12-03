#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
export PYTHONDONTWRITEBYTECODE=1
export OMP_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 MKL_NUM_THREADS=16 NUMEXPR_NUM_THREADS=16
exec /home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_integrity_benchmark_v13/driver.py run_defense_development "$@"
