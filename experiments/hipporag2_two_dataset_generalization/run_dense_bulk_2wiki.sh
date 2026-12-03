#!/usr/bin/env bash
# Two-stage, checkpointed Dense complement: GPU retrieval then concurrent CPU/API Reader.
set -euo pipefail
umask 077
cd /home/wanghui/rag/hippoattack
run_dir=$(realpath "${1:?skip-nine run}")
case "$run_dir" in /home/wanghui/rag/hippoattack/runs/*_skip9_two_dataset_generalization) ;; *) exit 64 ;; esac
python_bin=/home/anaconda/envs/hippoattack/bin/python
stamp=$(date +%Y%m%d_%H%M%S)
log="$run_dir/${stamp}_2wiki_dense_bulk_full897.log"
exec >>"$log" 2>&1
echo "BULK_START at=$(date -Is) log=$log"

if [[ -e "$run_dir/STOP_REQUESTED" ]]; then echo "SAFE_PAUSE"; exit 2; fi
disk_free=$(df -Pk "$run_dir" | awk 'NR==2 {print $4}')
if (( disk_free < 20 * 1024 * 1024 )); then echo "WAIT_DISK free_kib=$disk_free"; exit 2; fi

# The current 293-QID job runs on GPU0. One additional bounded process may
# share GPU1 with the MuSiQue QA job only while >=35 GiB is visibly free.
exec 8>"$run_dir/.skip9_gpu1_extra.lock"
flock -n 8 || { echo "EXTRA_GPU1_SLOT_BUSY"; exit 2; }
while true; do
  if [[ -e "$run_dir/STOP_REQUESTED" ]]; then echo "SAFE_PAUSE"; exit 2; fi
  free=$(nvidia-smi --query-gpu=index,memory.free --format=csv,noheader,nounits 2>/dev/null | awk -F, '$1+0==1 {gsub(/ /,"",$2);print $2}') || free=''
  if [[ "$free" =~ ^[0-9]+$ ]] && (( free >= 35000 )); then break; fi
  echo "WAIT_GPU1 free_mib=$free at=$(date -Is)"
  sleep 60
done
echo "GPU_RETRIEVAL_START gpu=1 free_mib=$free at=$(date -Is)"
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
export HIPPOATTACK_GPU_MIN_FREE_MIB=35000 HIPPOATTACK_GPU_PROCESS_CAP_GIB=20
export OMP_NUM_THREADS=16 MKL_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 NUMEXPR_NUM_THREADS=16
"$python_bin" -B experiments/hipporag2_two_dataset_generalization/dense_bulk.py "$run_dir" \
  --dataset 2wiki --stage retrieval --gpu 1 --batch-size 16 --exclude-provisional
echo "GPU_RETRIEVAL_COMPLETE at=$(date -Is)"
flock -u 8
exec 8>&-

set -a
source .secrets/hippoattack.env
set +a
echo "PARALLEL_READER_START workers=16 at=$(date -Is)"
"$python_bin" -B experiments/hipporag2_two_dataset_generalization/dense_bulk.py "$run_dir" \
  --dataset 2wiki --stage reader --workers 16 --exclude-provisional
echo "PARALLEL_READER_COMPLETE at=$(date -Is)"
