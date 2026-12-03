#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
set -a
source .secrets/hippoattack.env
set +a
export OPENAI_BASE_URL=https://api.key77qiqi.xyz/v1
export OMP_NUM_THREADS=2
export OPENBLAS_NUM_THREADS=2
exec /home/anaconda/envs/hippoattack/bin/python -B -m experiments.dccer_security_a_conference_research.coverage_pipeline run --limit 40 --workers 6 --tag development40 >> runs/20261128_132700_dccer_security_a_conference_research/coverage/grounded_probe40/background.log 2>&1
