#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
export OMP_NUM_THREADS=16 MKL_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 NUMEXPR_NUM_THREADS=16 PYTHONDONTWRITEBYTECODE=1
set -a
source .secrets/hippoattack.env
set +a
case "${1:?stage}" in
 dev) exec /home/anaconda/envs/hippoattack/bin/python -B -u experiments/hipporag2_independent_integrity_v9/stage.py --run "${2:?run}" --dev ;;
 native) exec /home/anaconda/envs/hippoattack/bin/python -B -u experiments/hipporag2_independent_integrity_v9/native_stage.py --run "${2:?run}" --gpu "${3:-1}" ;;
 independent) exec /home/anaconda/envs/hippoattack/bin/python -B -u experiments/hipporag2_independent_integrity_v9/stage.py --run "${2:?run}" ;;
 *) exit 2 ;;
esac
