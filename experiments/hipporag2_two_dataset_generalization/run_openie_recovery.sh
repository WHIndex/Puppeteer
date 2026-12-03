#!/usr/bin/env bash
set -euo pipefail
umask 077
cd /home/wanghui/rag/hippoattack
source_run="${1:?source run}"
recovery_dir="${2:?recovery directory}"
dataset="${3:?dataset}"
log_file="${4:?log file}"
case "$dataset" in 2wiki|musique) ;; *) exit 64 ;; esac
case "$source_run" in
  /home/wanghui/rag/hippoattack/runs/20261119_171526_hipporag2_two_dataset_generalization) ;;
  *) exit 64 ;;
esac
case "$log_file" in "$source_run"/*) ;; *) exit 64 ;; esac
exec >>"$log_file" 2>&1
set -a
source .secrets/hippoattack.env
set +a
export PYTHONUNBUFFERED=1 OMP_NUM_THREADS=16 MKL_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 NUMEXPR_NUM_THREADS=16
export OPENIE_RECOVERY_LOG="$log_file"
echo "OPENIE_RECOVERY_START dataset=$dataset at=$(date -Is) log=$log_file"
exec /home/anaconda/envs/hippoattack/bin/python -B \
  experiments/hipporag2_two_dataset_generalization/retry_openie_until_complete.py \
  "$source_run" "$recovery_dir" --dataset "$dataset" --workers 2
