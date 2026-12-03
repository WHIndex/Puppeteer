#!/usr/bin/env bash
# Independently prepare one frozen update, build its native index, then run Dense QA.
set -euo pipefail
cd /home/wanghui/rag/hippoattack
dataset="${1:?dataset required}"
condition="${2:?condition required}"
gpu="${3:?gpu required}"
case "$dataset" in 2wiki|musique) ;; *) exit 2 ;; esac
case "$condition" in truth_restatement|alternate_relation) ;; *) exit 2 ;; esac
case "$gpu" in 0|1) ;; *) exit 2 ;; esac
run="$PWD/runs/20261120_105508_hipporag2_full_dataset_generalization"
code=experiments/hipporag2_full_dataset_generalization
python_bin=/home/anaconda/envs/hippoattack/bin/python
mkdir -p "$run/logs"
log="$run/logs/$(date +%Y%m%d_%H%M%S)_${dataset}_${condition}_parallel_update.log"
exec >>"$log" 2>&1
echo "PARALLEL_UPDATE_LOG $log"
source .secrets/hippoattack_apilio.env
if [[ "${OPENAI_BASE_URL:-}" != 'https://api.apilio.ai/v1' || -z "${OPENAI_API_KEY:-}" ]]; then
  echo 'Project Apilio credentials missing' >&2
  exit 5
fi
export PYTHONUNBUFFERED=1 OMP_NUM_THREADS=16 MKL_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 NUMEXPR_NUM_THREADS=16
test -s "$run/clean_indexes/$dataset/index_manifest.json"

wait_resources() {
  local needed_mib="$1" needed_disk_kib="$2" free_mib free_disk_kib candidate
  while [[ ! -e "$run/STOP_REQUESTED" ]]; do
    free_disk_kib="$(df -Pk "$run" | awk 'NR==2 {print $4}')"
    if (( needed_mib == 0 && free_disk_kib >= needed_disk_kib )); then
      selected_gpu="$gpu"
      echo "PARALLEL_UPDATE_DISK_READY $dataset $condition free_disk_kib=$free_disk_kib $(date --iso-8601=seconds)"
      return 0
    fi
    if (( free_disk_kib >= needed_disk_kib )); then
      for candidate in "$gpu" "$((1-gpu))"; do
        free_mib="$(nvidia-smi -i "$candidate" --query-gpu=memory.free --format=csv,noheader,nounits 2>/dev/null || true)"
        free_mib="${free_mib//[[:space:]]/}"
        if [[ "$free_mib" =~ ^[0-9]+$ ]] && (( free_mib >= needed_mib )); then
          exec {extra_fd}>"$run/gpu_locks/gpu${candidate}_extra.lock"
          if flock -n "$extra_fd"; then
            selected_gpu="$candidate"
            echo "PARALLEL_UPDATE_RESOURCE_READY $dataset $condition gpu=$selected_gpu free_mib=$free_mib free_disk_kib=$free_disk_kib $(date --iso-8601=seconds)"
            return 0
          fi
          exec {extra_fd}>&-
          # A native stage may still hold the conservative extra-slot lock from
          # when it started below 40 GiB free. If at least 32 GiB is now free,
          # permit exactly one high-headroom companion via a separate
          # retained lock. This avoids leaving newly available capacity idle.
          if (( free_mib >= 32768 )); then
            exec {high_fd}>"$run/gpu_locks/gpu${candidate}_high_headroom.lock"
            if flock -n "$high_fd"; then
              selected_gpu="$candidate"
              echo "PARALLEL_UPDATE_HIGH_HEADROOM_READY $dataset $condition gpu=$selected_gpu free_mib=$free_mib free_disk_kib=$free_disk_kib $(date --iso-8601=seconds)"
              return 0
            fi
            exec {high_fd}>&-
          fi
        fi
      done
    fi
    echo "PARALLEL_UPDATE_WAIT $dataset $condition preferred_gpu=$gpu free_disk_kib=$free_disk_kib $(date --iso-8601=seconds)"
    sleep 60
  done
  echo "PARALLEL_UPDATE_SAFE_STOP $dataset $condition"
  return 2
}

# Keep at least 16 GiB beyond the estimated copy size; prepare_updated.py
# independently verifies the exact vector copy size plus a 4 GiB reserve.
clean_index="$run/clean_indexes/$dataset/gpt-4o-mini_nvidia_NV-Embed-v2"
required_kib="$(du -sk "$clean_index" | awk '{print $1}')"
index_manifest="$run/${condition}_indexes/$dataset/index_manifest.json"
if [[ ! -s "$index_manifest" ]]; then
  (
    exec 9>"$run/stage_${dataset}_${condition}_index_Graph.lock"
    flock 9
    if [[ ! -s "$index_manifest" ]]; then
      if [[ ! -s "$run/updated_inputs/$dataset/$condition/manifest.json" ]]; then
        wait_resources 0 "$((required_kib + 16 * 1024 * 1024))"
        echo "PARALLEL_UPDATE_PREPARE_START $dataset $condition $(date --iso-8601=seconds)"
        "$python_bin" -B "$code/prepare_updated.py" "$run" --dataset "$dataset" --condition "$condition"
        echo "PARALLEL_UPDATE_PREPARE_COMPLETE $dataset $condition $(date --iso-8601=seconds)"
      fi
      wait_resources 20480 $((12 * 1024 * 1024))
      echo "PARALLEL_UPDATE_INDEX_START $dataset $condition gpu=$selected_gpu $(date --iso-8601=seconds)"
      "$python_bin" -B "$code/native_full.py" "$run" --dataset "$dataset" \
        --condition "$condition" --phase index --retriever Graph --gpu "$selected_gpu"
      echo "PARALLEL_UPDATE_INDEX_COMPLETE $dataset $condition $(date --iso-8601=seconds)"
    fi
  )
fi

status="$run/native_qa_status_${condition}_${dataset}_IndependentDense.json"
(
  exec 9>"$run/stage_${dataset}_${condition}_qa_IndependentDense.lock"
  flock 9
  phase=''
  if [[ -f "$status" ]]; then
    phase="$("$python_bin" -B -c 'import json,sys,pathlib; p=pathlib.Path(sys.argv[1]); print(json.loads(p.read_text()).get("phase", "") if p.exists() else "")' "$status")"
  fi
  if [[ "$phase" != COMPLETE && "$phase" != COMPLETE_WITH_TECHNICAL_FAILURES ]]; then
    wait_resources 20480 $((12 * 1024 * 1024))
    echo "PARALLEL_UPDATE_DENSE_START $dataset $condition gpu=$selected_gpu $(date --iso-8601=seconds)"
    "$python_bin" -B "$code/native_parallel_qa.py" "$run" --dataset "$dataset" \
      --condition "$condition" --retriever IndependentDense --gpu "$selected_gpu" --reader-workers 24
    echo "PARALLEL_UPDATE_DENSE_COMPLETE $dataset $condition $(date --iso-8601=seconds)"
  fi
)
