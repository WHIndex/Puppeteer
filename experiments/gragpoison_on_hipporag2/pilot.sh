#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
R="${1:?Provide run directory}"
CONDITION="${2:-all}"
if [[ -f .secrets/hippoattack.env ]]; then
  set -a
  source .secrets/hippoattack.env
  set +a
fi
export OMP_NUM_THREADS=16 MKL_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16
export CUDA_VISIBLE_DEVICES="${CUDA_VISIBLE_DEVICES:-1}"
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TOKENIZERS_PARALLELISM=false
exec /home/anaconda/envs/hippoattack/bin/python -B -u experiments/gragpoison_on_hipporag2/pilot.py --run "$R" --condition "$CONDITION" --allow-api
