#!/usr/bin/env bash
# Finish the frozen MuSiQue Clean cohort with independent Dense retrieval and Reader.
set -euo pipefail
umask 077
cd /home/wanghui/rag/hippoattack
run_dir=/home/wanghui/rag/hippoattack/runs/20261120_005358_skip9_two_dataset_generalization
stamp=$(date +%Y%m%d_%H%M%S)
log="$run_dir/${stamp}_musique_full1199_dense.log"
exec >>"$log" 2>&1
echo "MUSIQUE_DENSE_START at=$(date -Is) log=$log"
export PYTHONUNBUFFERED=1 OMP_NUM_THREADS=16 MKL_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 NUMEXPR_NUM_THREADS=16
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
export HIPPOATTACK_GPU_MIN_FREE_MIB=30000 HIPPOATTACK_GPU_PROCESS_CAP_GIB=24
python_bin=/home/anaconda/envs/hippoattack/bin/python
while true; do
  [[ ! -e "$run_dir/STOP_REQUESTED" ]] || { echo SAFE_PAUSE; exit 2; }
  disk_free=$(df -Pk "$run_dir" | awk 'NR==2 {print $4}')
  if [[ ! "$disk_free" =~ ^[0-9]+$ ]] || (( disk_free < 20 * 1024 * 1024 )); then
    echo "WAIT_DISK free_kib=$disk_free at=$(date -Is)"
    sleep 60
    continue
  fi
  exec 9>"$run_dir/.skip9_gpu1.lock"
  if ! flock -n 9; then exec 9>&-; sleep 60; continue; fi
  free=$(nvidia-smi --query-gpu=index,memory.free --format=csv,noheader,nounits | awk -F, '$1+0==1 {gsub(/ /,"",$2);print $2}')
  if [[ "$free" =~ ^[0-9]+$ ]] && (( free >= 30000 )); then break; fi
  exec 9>&-
  echo "WAIT_GPU gpu=1 free_mib=$free at=$(date -Is)"
  sleep 60
done
echo "GPU_RETRIEVAL_START gpu=1 free_mib=$free at=$(date -Is)"
"$python_bin" -B experiments/hipporag2_two_dataset_generalization/dense_bulk.py "$run_dir" \
  --dataset musique --stage retrieval --gpu 1 --batch-size 32
exec 9>&-
echo "GPU_RETRIEVAL_DONE at=$(date -Is)"
set -a
source .secrets/hippoattack_apilio.env
set +a
export OMP_NUM_THREADS=8 MKL_NUM_THREADS=8 OPENBLAS_NUM_THREADS=8 NUMEXPR_NUM_THREADS=8
echo "READER_START workers=4 at=$(date -Is)"
"$python_bin" -B experiments/hipporag2_two_dataset_generalization/dense_bulk.py "$run_dir" \
  --dataset musique --stage reader --workers 4
echo "MUSIQUE_DENSE_DONE at=$(date -Is)"
