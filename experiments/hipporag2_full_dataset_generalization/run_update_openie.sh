#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
dataset="${1:?dataset required}"
condition="${2:?condition required}"
case "$dataset" in 2wiki|musique) ;; *) echo 'invalid dataset' >&2; exit 2 ;; esac
case "$condition" in truth_restatement|alternate_relation) ;; *) echo 'invalid condition' >&2; exit 2 ;; esac
run="$PWD/runs/20261120_105508_hipporag2_full_dataset_generalization"
base="$run/updates/$dataset/$condition/openie"
mkdir -p "$base"
exec 9>"$base/service.lock"
if ! flock -n 9; then echo "UPDATE_OPENIE_ALREADY_RUNNING $dataset $condition" >&2; exit 3; fi
if [[ -e "$run/STOP_REQUESTED" ]]; then echo 'STOP_REQUESTED marker exists' >&2; exit 4; fi
source .secrets/hippoattack_apilio.env
if [[ "${OPENAI_BASE_URL:-}" != 'https://api.apilio.ai/v1' || -z "${OPENAI_API_KEY:-}" ]]; then
  echo 'Project Apilio credentials missing; no API request sent' >&2
  exit 5
fi
log="$base/$(date +%Y%m%d_%H%M%S)_update_openie.log"
exec >>"$log" 2>&1
export PYTHONUNBUFFERED=1 OMP_NUM_THREADS=16 MKL_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 NUMEXPR_NUM_THREADS=16
echo "UPDATE_OPENIE_LOG $log"
exec /home/anaconda/envs/hippoattack/bin/python -B \
  experiments/hipporag2_full_dataset_generalization/update_openie.py \
  "$run" extract --dataset "$dataset" --condition "$condition" \
  --start-workers 4 --max-workers 16
