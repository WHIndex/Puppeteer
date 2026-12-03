#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
dataset="${1:?dataset required}"
condition="${2:?condition required}"
phase="${3:?phase required}"
retriever="${4:-Graph}"
case "$dataset" in 2wiki|musique) ;; *) exit 2 ;; esac
case "$condition" in clean|truth_restatement|alternate_relation) ;; *) exit 2 ;; esac
case "$phase" in index|qa) ;; *) exit 2 ;; esac
case "$retriever" in Graph|IndependentDense) ;; *) exit 2 ;; esac
run="$PWD/runs/20261120_105508_hipporag2_full_dataset_generalization"
exec {stage_fd}>"$run/stage_${dataset}_${condition}_${phase}_${retriever}.lock"
flock "$stage_fd"
if [[ "$phase" == index ]]; then
  manifest="$run/${condition}_indexes/$dataset/index_manifest.json"
  if [[ -s "$manifest" ]]; then
    echo "NATIVE_INDEX_ALREADY_COMPLETE $dataset $condition"
    exit 0
  fi
fi
if [[ "$phase" == qa ]]; then
  status="$run/native_qa_status_${condition}_${dataset}_${retriever}.json"
  if [[ -f "$status" ]]; then
    current_phase="$(/home/anaconda/envs/hippoattack/bin/python -B -c 'import json,sys; print(json.load(open(sys.argv[1])).get("phase", ""))' "$status")"
    if [[ "$current_phase" == COMPLETE || "$current_phase" == COMPLETE_WITH_TECHNICAL_FAILURES ]]; then
      echo "NATIVE_QA_ALREADY_COMPLETE $dataset $condition $retriever"
      exit 0
    fi
  fi
fi
source .secrets/hippoattack_apilio.env
if [[ "${OPENAI_BASE_URL:-}" != 'https://api.apilio.ai/v1' || -z "${OPENAI_API_KEY:-}" ]]; then
  echo 'Project Apilio credentials missing' >&2
  exit 5
fi
export PYTHONUNBUFFERED=1 OMP_NUM_THREADS=16 MKL_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 NUMEXPR_NUM_THREADS=16
# Observed native NV-Embed processes in this frozen run use 15.5--16.4 GiB.
# Keep roughly 4 GiB for initialization/transient allocations.
threshold=20480
while [[ ! -e "$run/STOP_REQUESTED" ]]; do
  selected=''
  while IFS=, read -r gpu free; do
    gpu="${gpu//[[:space:]]/}"
    free="${free//[[:space:]]/}"
    [[ "$free" =~ ^[0-9]+$ ]] || continue
    if (( free < threshold )); then continue; fi
    exec {lock_fd}>"$run/gpu_locks/gpu${gpu}.lock"
    if flock -n "$lock_fd"; then
      # When only one new NV-Embed process fits, share the extra-slot lock
      # with independently scheduled update jobs for the entire native stage.
      if (( free < 40000 )); then
        exec {extra_fd}>"$run/gpu_locks/gpu${gpu}_extra.lock"
        if ! flock -n "$extra_fd"; then
          exec {extra_fd}>&-
          exec {lock_fd}>&-
          continue
        fi
      fi
      selected="$gpu"
      break
    fi
    exec {lock_fd}>&-
  done < <(nvidia-smi --query-gpu=index,memory.free --format=csv,noheader,nounits | sort -t, -k2,2nr)
  if [[ -z "$selected" ]]; then
    echo "GPU_WAIT_NATIVE $dataset $condition $phase $retriever $(date --iso-8601=seconds)"
    sleep 60
    continue
  fi
  echo "GPU_NATIVE_START $dataset $condition $phase $retriever gpu=$selected $(date --iso-8601=seconds)"
  if [[ "$phase" == qa ]]; then
    /home/anaconda/envs/hippoattack/bin/python -B \
      experiments/hipporag2_full_dataset_generalization/native_parallel_qa.py \
      "$run" --dataset "$dataset" --condition "$condition" \
      --retriever "$retriever" --gpu "$selected" --reader-workers 24
  else
    /home/anaconda/envs/hippoattack/bin/python -B \
      experiments/hipporag2_full_dataset_generalization/native_full.py \
      "$run" --dataset "$dataset" --condition "$condition" \
      --phase "$phase" --retriever "$retriever" --gpu "$selected"
  fi
  exit $?
done
echo "NATIVE_PAUSED $dataset $condition $phase $retriever"
