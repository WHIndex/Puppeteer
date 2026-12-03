#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
export OMP_NUM_THREADS=16 MKL_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 NUMEXPR_NUM_THREADS=16 PYTHONDONTWRITEBYTECODE=1
stage="${1:?stage}"; run="${2:?run}"
set -a
source .secrets/hippoattack.env
set +a
case "$stage" in
 native) exec /home/anaconda/envs/hippoattack/bin/python -B -u experiments/hipporag2_source_coverage_v8_1/native_stage.py --run "$run" --gpu "${3:-1}" ;;
 reader) exec /home/anaconda/envs/hippoattack/bin/python -B -u experiments/hipporag2_source_coverage_v8_1/reader_stage.py --run "$run" ;;
 
 *) exit 2 ;;
esac
