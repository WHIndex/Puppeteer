#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
set -a
source .secrets/hippoattack.env
set +a
export OPENAI_BASE_URL=https://api.key77qiqi.xyz/v1
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=4 OMP_NUM_THREADS=4
exec /home/anaconda/envs/hippoattack/bin/python -B -m experiments.dccer_hybrid_competing_evidence.pipeline controller \
  --run /home/wanghui/rag/hippoattack/runs/20261128_165726_dccer_hybrid_competing_evidence
