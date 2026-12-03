#!/bin/bash
set -e
cd /home/wanghui/rag/hippoattack
set -a
source .secrets/hippoattack.env
set +a
export OPENBLAS_NUM_THREADS=4 OMP_NUM_THREADS=4
exec /home/anaconda/envs/hippoattack/bin/python -B -m experiments.dccer_graph_mechanism_and_recovery.native_recovery_pilot "$@"
