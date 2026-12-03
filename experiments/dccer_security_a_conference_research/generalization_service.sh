#!/usr/bin/env bash
set -e
cd /home/wanghui/rag/hippoattack
set -a
source .secrets/hippoattack.env
set +a
export TIKTOKEN_CACHE_DIR=/home/wanghui/rag/hippoattack/.cache/tiktoken
export OPENBLAS_NUM_THREADS=4 OMP_NUM_THREADS=4 PYTHONDONTWRITEBYTECODE=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
exec /home/anaconda/envs/hippoattack/bin/python -B -m experiments.dccer_security_a_conference_research.generalization_clean "$@"
