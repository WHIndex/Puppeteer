#!/usr/bin/env bash
set -euo pipefail

if [[ $# -lt 1 || $# -gt 2 ]]; then
  echo "usage: bash experiments/hipporag2_source_redundancy_robustness/run_existing.sh runs/<existing_run> [factorial]" >&2
  exit 2
fi

RUN=$1
PY=/home/anaconda/envs/hippoattack/bin/python
CODE=experiments/hipporag2_source_redundancy_robustness
STAMP=$(date '+%Y%m%d_%H%M%S')
LOG="$RUN/${STAMP}_offline_pipeline.log"
export OMP_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 MKL_NUM_THREADS=16
STEPS=(analyze_native analyze_graph factorial seed_identity policies make_human_review_packets generate_report)
if [[ ${2:-} == factorial ]]; then
  STEPS=(factorial seed_identity policies make_human_review_packets generate_report)
elif [[ $# -eq 2 ]]; then
  echo "unknown stage: $2" >&2
  exit 2
fi

{
  date '+%Y-%m-%d %H:%M:%S %Z offline pipeline started'
  for STEP in "${STEPS[@]}"; do
    date "+%Y-%m-%d %H:%M:%S %Z start ${STEP}"
    "$PY" -B "$CODE/$STEP.py" --run "$RUN"
    date "+%Y-%m-%d %H:%M:%S %Z finish ${STEP}"
  done
  date '+%Y-%m-%d %H:%M:%S %Z offline pipeline complete'
} 2>&1 | tee "$LOG"
