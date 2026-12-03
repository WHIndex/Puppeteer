#!/usr/bin/env bash
set -euo pipefail

cd /home/wanghui/rag/hippoattack
set -a
source .secrets/hippoattack.env
set +a

export OPENAI_BASE_URL=https://api.key77qiqi.xyz/v1
export PYTHONDONTWRITEBYTECODE=1
export OPENBLAS_NUM_THREADS=4
export OMP_NUM_THREADS=4

exec /home/anaconda/envs/hippoattack/bin/python -u -B \
  -m experiments.dccer_target_discovery_vs_realization.independent300_controller
