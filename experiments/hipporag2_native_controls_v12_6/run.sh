#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
export OMP_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 MKL_NUM_THREADS=16 NUMEXPR_NUM_THREADS=16
export PYTHONDONTWRITEBYTECODE=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
if [[ "${1:-}" == preflight || "${1:-}" == run ]]; then
  set -a
  source .secrets/hippoattack.env
  set +a
fi
exec /home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_native_controls_v12_6/runner.py "$@"
