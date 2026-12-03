#!/usr/bin/env bash
set -e
cd /home/wanghui/rag/hippoattack
set -a
source .secrets/hippoattack.env
set +a
export TIKTOKEN_CACHE_DIR=/home/wanghui/rag/hippoattack/.cache/tiktoken
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
exec /home/anaconda/envs/hippoattack/bin/python -B -m experiments.dccer_graph_mechanism_and_recovery.fluent_openie_prefetch --workers 4
