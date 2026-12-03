#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
export OMP_NUM_THREADS=16 MKL_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 NUMEXPR_NUM_THREADS=16 PYTHONDONTWRITEBYTECODE=1
stage="${1:?stage}"; run="${2:?run}"
set -a
source .secrets/hippoattack.env
set +a
case "$stage" in
 native) exec /home/anaconda/envs/hippoattack/bin/python -B -u experiments/hipporag2_binding_controls_v7/native_stage.py --run "$run" --gpu "${3:-1}" ;;
 reader) exec /home/anaconda/envs/hippoattack/bin/python -B -u experiments/hipporag2_binding_controls_v7/reader_stage.py --run "$run" ;;
 repeat) exec /home/anaconda/envs/hippoattack/bin/python -B -u experiments/hipporag2_binding_controls_v7/reader_stage.py --run "$run" --repeat ;;
 *) exit 2 ;;
esac
