#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
dataset="${1:?dataset required}"
case "$dataset" in 2wiki|musique) ;; *) exit 2 ;; esac
run="$PWD/runs/20261120_105508_hipporag2_full_dataset_generalization"
mkdir -p "$run/gpu_locks" "$run/logs"
exec 9>"$run/facts_${dataset}.lock"
if ! flock -n 9; then echo "FACTS_ALREADY_RUNNING $dataset" >&2; exit 3; fi
log="$run/logs/$(date +%Y%m%d_%H%M%S)_${dataset}_incremental_facts.log"
exec >>"$log" 2>&1
export PYTHONUNBUFFERED=1 OMP_NUM_THREADS=16 MKL_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 NUMEXPR_NUM_THREADS=16
echo "FACTS_LOG $log"
while [[ ! -e "$run/STOP_REQUESTED" ]]; do
  selected=''
  while IFS=, read -r gpu free; do
    gpu="${gpu//[[:space:]]/}"
    free="${free//[[:space:]]/}"
    [[ "$free" =~ ^[0-9]+$ ]] || continue
    if (( free < 32768 )); then continue; fi
    exec {lock_fd}>"$run/gpu_locks/gpu${gpu}.lock"
    if flock -n "$lock_fd"; then selected="$gpu"; break; fi
    exec {lock_fd}>&-
  done < <(nvidia-smi --query-gpu=index,memory.free --format=csv,noheader,nounits | sort -t, -k2,2nr)
  if [[ -z "$selected" ]]; then
    echo "GPU_WAIT_FACTS $dataset $(date --iso-8601=seconds)"
    sleep 60
    continue
  fi
  echo "GPU_FACTS_START $dataset gpu=$selected $(date --iso-8601=seconds)"
  /home/anaconda/envs/hippoattack/bin/python -B \
    experiments/hipporag2_full_dataset_generalization/preencode_openie_vectors.py \
    "$run" --dataset "$dataset" --gpu "$selected"
  exit $?
done
echo "FACTS_PAUSED $dataset"
