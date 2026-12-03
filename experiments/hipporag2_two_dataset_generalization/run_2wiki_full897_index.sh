#!/usr/bin/env bash
# Wait for complete OpenIE, claim one GPU, and rebuild one isolated native graph.
set -euo pipefail
umask 077
cd /home/wanghui/rag/hippoattack
condition="${1:?truth_restatement or alternate_relation}"
case "$condition" in truth_restatement|alternate_relation) ;; *) exit 64 ;; esac
run_dir=/home/wanghui/rag/hippoattack/runs/20261120_005358_skip9_two_dataset_generalization
materials="$run_dir/analysis/full_all_questions_v4/2wiki/materials_v1"
stamp=$(date +%Y%m%d_%H%M%S)
log="$materials/${stamp}_${condition}_native_index.log"
exec >>"$log" 2>&1
echo "UPDATE_INDEX_WATCH_START condition=$condition at=$(date -Is) log=$log"
python_bin=/home/anaconda/envs/hippoattack/bin/python
while [[ ! -s "$run_dir/${condition}_indexes/2wiki/openie_reuse_manifest.json" ]]; do
  if [[ -e "$run_dir/STOP_REQUESTED" ]]; then echo "SAFE_PAUSE"; exit 2; fi
  status="$materials/native_updates/$condition/status.json"
  if [[ -f "$status" ]]; then
    phase=$("$python_bin" -B -c 'import json,sys;print(json.load(open(sys.argv[1])).get("phase"))' "$status")
    if [[ "$phase" == EXTRACTION_INCOMPLETE ]]; then
      echo "BLOCKED_OPENIE_INCOMPLETE condition=$condition at=$(date -Is)"
      exit 2
    fi
  fi
  echo "WAIT_OPENIE condition=$condition at=$(date -Is)"
  sleep 60
done

export PYTHONUNBUFFERED=1 OMP_NUM_THREADS=16 MKL_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 NUMEXPR_NUM_THREADS=16
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
export HIPPOATTACK_GPU_MIN_FREE_MIB=35000 HIPPOATTACK_GPU_PROCESS_CAP_GIB=20
order='0 1'
if [[ "$condition" == alternate_relation ]]; then order='1 0'; fi
while true; do
  if [[ -e "$run_dir/STOP_REQUESTED" ]]; then echo "SAFE_PAUSE"; exit 2; fi
  disk_free=$(df -Pk "$run_dir" | awk 'NR==2 {print $4}')
  if [[ ! "$disk_free" =~ ^[0-9]+$ ]] || (( disk_free < 20 * 1024 * 1024 )); then
    echo "WAIT_DISK condition=$condition free_kib=$disk_free at=$(date -Is)"
    sleep 60
    continue
  fi
  gpu_claim=''
  for gpu in $order; do
    exec 9>"$run_dir/.skip9_gpu${gpu}.lock"
    if ! flock -n 9; then exec 9>&-; continue; fi
    free=$(nvidia-smi --query-gpu=index,memory.free --format=csv,noheader,nounits 2>/dev/null | awk -F, -v i="$gpu" '$1+0==i {gsub(/ /,"",$2);print $2}') || free=''
    if [[ "$free" =~ ^[0-9]+$ ]] && (( free >= 35000 )); then gpu_claim="$gpu"; break; fi
    exec 9>&-
  done
  if [[ -z "$gpu_claim" ]]; then
    echo "WAIT_GPU condition=$condition at=$(date -Is)"
    sleep 60
    continue
  fi
  echo "GPU_INDEX_START condition=$condition gpu=$gpu_claim free_mib=$free at=$(date -Is)"
  if "$python_bin" -B experiments/hipporag2_two_dataset_generalization/index_2wiki_full897_update.py \
      --condition "$condition" --gpu "$gpu_claim"; then rc=0; else rc=$?; fi
  exec 9>&-
  if (( rc == 0 )); then
    echo "GPU_INDEX_DONE condition=$condition at=$(date -Is)"
    exit 0
  fi
  if (( rc == 75 )); then
    echo "RETRY_GPU_OOM condition=$condition at=$(date -Is)"
    sleep 60
    continue
  fi
  echo "GPU_INDEX_FAILED condition=$condition code=$rc at=$(date -Is)"
  exit "$rc"
done
