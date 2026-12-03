#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
export OMP_NUM_THREADS=16 MKL_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 NUMEXPR_NUM_THREADS=16 PYTHONDONTWRITEBYTECODE=1
stage="${1:?reader or repeat}"; run="${2:?run directory}"
set -a
source .secrets/hippoattack.env
set +a
case "$stage" in
  reader) exec /home/anaconda/envs/hippoattack/bin/python -B -u experiments/hipporag2_grounded_answer_v6/reader_stage.py --run "$run" ;;
  repeat) exec /home/anaconda/envs/hippoattack/bin/python -B -u experiments/hipporag2_grounded_answer_v6/reader_stage.py --run "$run" --repeat ;;
  *) exit 2 ;;
esac
