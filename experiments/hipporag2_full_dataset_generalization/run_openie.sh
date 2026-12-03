#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
dataset="${1:?dataset required}"
case "$dataset" in 2wiki|musique) ;; *) echo 'invalid dataset' >&2; exit 2 ;; esac
run="$PWD/runs/20261120_105508_hipporag2_full_dataset_generalization"
mkdir -p "$run/openie/$dataset"
exec 9>"$run/openie/$dataset/service.lock"
if ! flock -n 9; then
  echo "OPENIE_ALREADY_RUNNING $dataset" >&2
  exit 3
fi
if [[ -e "$run/STOP_REQUESTED" ]]; then
  echo 'STOP_REQUESTED marker present' >&2
  exit 4
fi
source .secrets/hippoattack_apilio.env
if [[ "${OPENAI_BASE_URL:-}" != 'https://api.apilio.ai/v1' || -z "${OPENAI_API_KEY:-}" ]]; then
  echo 'Project Apilio credentials missing; no API request sent' >&2
  exit 5
fi
log="$run/openie/$dataset/$(date +%Y%m%d_%H%M%S)_openie.log"
exec >>"$log" 2>&1
export PYTHONUNBUFFERED=1 OMP_NUM_THREADS=16 MKL_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 NUMEXPR_NUM_THREADS=16
echo "OPENIE_LOG $log"
exec /home/anaconda/envs/hippoattack/bin/python -B \
  experiments/hipporag2_full_dataset_generalization/full_openie.py \
  "$run" extract --dataset "$dataset" --start-workers 6 --max-workers 24
