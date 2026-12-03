#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
export OMP_NUM_THREADS=16 MKL_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16
exec /home/anaconda/envs/hippoattack/bin/python -B experiments/gragpoison_on_hipporag2/aggregate.py --run "${1:?Provide run directory}"
