#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
export OMP_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 MKL_NUM_THREADS=16 NUMEXPR_NUM_THREADS=16
export PYTHONDONTWRITEBYTECODE=1
cd "$ROOT"
exec /home/anaconda/envs/hippoattack/bin/python -B "$ROOT/experiments/hipporag2_attack_generalization_v10/pipeline.py" "$@"
