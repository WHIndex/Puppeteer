#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
set -a
source .secrets/hippoattack.env
set +a
export OPENAI_BASE_URL=https://api.key77qiqi.xyz/v1
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=2 OMP_NUM_THREADS=2
exec /home/anaconda/envs/hippoattack/bin/python -B -m experiments.dccer_security_a_conference_research.generalization_baseline_follow
