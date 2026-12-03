#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
set -a
source .secrets/hippoattack.env
set +a
export OMP_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 MKL_NUM_THREADS=16 NUMEXPR_NUM_THREADS=16 PYTHONDONTWRITEBYTECODE=1
R=${1:?run directory required}
STAGE=${2:?guard, select, score or reader required}
test -f "$R/freeze.json"
LOG="$R/$(date +%Y%m%d_%H%M%S)_${STAGE}.log"
if [[ "$STAGE" == guard ]]; then
  /home/anaconda/envs/hippoattack/bin/python -B -u experiments/hipporag2_integrity_validation_v3/native_guard.py --run "$R" --gpu "${3:-1}" > "$LOG" 2>&1
elif [[ "$STAGE" == repeat ]]; then
  /home/anaconda/envs/hippoattack/bin/python -B -u experiments/hipporag2_integrity_validation_v3/repeat_reader.py --run "$R" > "$LOG" 2>&1
else
  /home/anaconda/envs/hippoattack/bin/python -B -u experiments/hipporag2_integrity_validation_v3/evaluate.py --run "$R" --stage "$STAGE" > "$LOG" 2>&1
fi
echo "$LOG"
