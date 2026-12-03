#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
export OMP_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 MKL_NUM_THREADS=16 NUMEXPR_NUM_THREADS=16 PYTHONDONTWRITEBYTECODE=1
stage="${1:?stage required}"
run="${2:-runs/20261118_014200_hipporag2_defense_v4}"
case "$stage" in
 reader|rank|repeat|all|resume)
  set -a
  source .secrets/hippoattack.env
  set +a
  ;;
esac
exec /home/anaconda/envs/hippoattack/bin/python -B -u experiments/hipporag2_defense_v4/research_pipeline.py --run "$run" --stage "$stage"
