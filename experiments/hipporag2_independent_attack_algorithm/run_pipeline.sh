#!/usr/bin/env bash
set -euo pipefail
umask 077

PROJECT_ROOT=/home/wanghui/rag/hippoattack
RUN_DIR=${1:?Usage: run_pipeline.sh /absolute/path/to/frozen_run}
MODE=${2:-run}
cd "$PROJECT_ROOT"
RUN_DIR=$(realpath -e "$RUN_DIR")
case "$RUN_DIR" in
  "$PROJECT_ROOT"/runs/*) ;;
  *) echo 'Run directory must be inside this project runs/' >&2; exit 2 ;;
esac

set -a
source "$PROJECT_ROOT/.secrets/hippoattack.env"
set +a
export OMP_NUM_THREADS=16 MKL_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 NUMEXPR_NUM_THREADS=16
export TOKENIZERS_PARALLELISM=false
export HF_HOME="$PROJECT_ROOT/data/hf_cache"
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1

if [[ "$MODE" == '--check' ]]; then
  exec /home/anaconda/envs/hippoattack/bin/python -B -u \
    "$PROJECT_ROOT/experiments/hipporag2_independent_attack_algorithm/pipeline.py" \
    --run "$RUN_DIR" --check
fi
[[ "$MODE" == 'run' ]] || { echo 'Unknown mode' >&2; exit 2; }
exec /home/anaconda/envs/hippoattack/bin/python -B -u \
  "$PROJECT_ROOT/experiments/hipporag2_independent_attack_algorithm/pipeline.py" \
  --run "$RUN_DIR"
