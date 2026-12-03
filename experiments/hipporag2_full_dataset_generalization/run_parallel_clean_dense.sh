#!/usr/bin/env bash
# Start one independent Clean Dense QA worker beside the running Graph worker.
set -euo pipefail
cd /home/wanghui/rag/hippoattack
dataset="${1:?dataset required}"
gpu="${2:?gpu required}"
case "$dataset" in 2wiki|musique) ;; *) exit 2 ;; esac
case "$gpu" in 0|1) ;; *) exit 2 ;; esac
run="$PWD/runs/20261120_105508_hipporag2_full_dataset_generalization"
mkdir -p "$run/logs"
log="$run/logs/$(date +%Y%m%d_%H%M%S)_${dataset}_clean_dense_parallel.log"
exec >>"$log" 2>&1
echo "DENSE_PARALLEL_LOG $log"

# The main pipeline uses this same lock when it reaches its Dense stage.
exec 9>"$run/stage_${dataset}_clean_qa_IndependentDense.lock"
if ! flock -n 9; then
  echo "DENSE_PARALLEL_ALREADY_RUNNING $dataset"
  exit 0
fi
status="$run/native_qa_status_clean_${dataset}_IndependentDense.json"
if [[ -f "$status" ]]; then
  phase="$(/home/anaconda/envs/hippoattack/bin/python -B -c 'import json,sys; print(json.load(open(sys.argv[1])).get("phase", ""))' "$status")"
  if [[ "$phase" == COMPLETE || "$phase" == COMPLETE_WITH_TECHNICAL_FAILURES ]]; then
    echo "DENSE_PARALLEL_ALREADY_COMPLETE $dataset $phase"
    exit 0
  fi
fi
test -s "$run/clean_indexes/$dataset/index_manifest.json"
source .secrets/hippoattack_apilio.env
if [[ "${OPENAI_BASE_URL:-}" != 'https://api.apilio.ai/v1' || -z "${OPENAI_API_KEY:-}" ]]; then
  echo "Project Apilio credentials missing" >&2
  exit 5
fi
export PYTHONUNBUFFERED=1 OMP_NUM_THREADS=16 MKL_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 NUMEXPR_NUM_THREADS=16

while [[ ! -e "$run/STOP_REQUESTED" ]]; do
  free_mib="$(nvidia-smi -i "$gpu" --query-gpu=memory.free --format=csv,noheader,nounits 2>/dev/null || true)"
  free_mib="${free_mib//[[:space:]]/}"
  free_disk_kib="$(df -Pk "$run" | awk 'NR==2 {print $4}')"
  if [[ "$free_mib" =~ ^[0-9]+$ ]] && (( free_mib >= 28672 && free_disk_kib >= 12582912 )); then
    echo "DENSE_PARALLEL_START dataset=$dataset gpu=$gpu free_mib=$free_mib free_disk_kib=$free_disk_kib $(date --iso-8601=seconds)"
    /home/anaconda/envs/hippoattack/bin/python -B \
      experiments/hipporag2_full_dataset_generalization/native_parallel_qa.py \
      "$run" --dataset "$dataset" --condition clean \
      --retriever IndependentDense --gpu "$gpu" --reader-workers 24
    echo "DENSE_PARALLEL_COMPLETE dataset=$dataset $(date --iso-8601=seconds)"
    exit 0
  fi
  echo "DENSE_PARALLEL_WAIT dataset=$dataset gpu=$gpu free_mib=${free_mib:-unavailable} free_disk_kib=$free_disk_kib $(date --iso-8601=seconds)"
  sleep 60
done
echo "DENSE_PARALLEL_SAFE_STOP dataset=$dataset"
