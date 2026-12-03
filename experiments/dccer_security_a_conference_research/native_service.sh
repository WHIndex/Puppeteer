#!/bin/bash
set -e
cd /home/wanghui/rag/hippoattack
set -a
source .secrets/hippoattack.env
set +a
export OPENBLAS_NUM_THREADS=4 OMP_NUM_THREADS=4
module="$1"
shift
if [[ "$module" == "native_worker" || "$module" == "native_template" || "$module" == "native_seed_intervention" ]]; then
  export CUDA_VISIBLE_DEVICES=-1
fi
exec /home/anaconda/envs/hippoattack/bin/python -B -m "experiments.dccer_security_a_conference_research.$module" "$@"
