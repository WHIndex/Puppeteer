#!/usr/bin/env bash
# CPU/API Reader for the 604 frozen Dense retrieval results outside the active 293-QID job.
set -euo pipefail
umask 077
cd /home/wanghui/rag/hippoattack
run_dir=/home/wanghui/rag/hippoattack/runs/20261120_005358_skip9_two_dataset_generalization
stamp=$(date +%Y%m%d_%H%M%S)
log="$run_dir/${stamp}_2wiki_dense_bulk_reader_604.log"
exec >>"$log" 2>&1
echo "DENSE_BULK_READER_LAUNCH at=$(date -Is) log=$log"
set -a
case "${HIPPOATTACK_API_PROVIDER:-primary}" in
  primary) source .secrets/hippoattack.env ;;
  apilio) source .secrets/hippoattack_apilio.env ;;
  *) echo "Unsupported project API provider" >&2; exit 64 ;;
esac
set +a
export PYTHONUNBUFFERED=1 OMP_NUM_THREADS=8 MKL_NUM_THREADS=8 OPENBLAS_NUM_THREADS=8 NUMEXPR_NUM_THREADS=8
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
/home/anaconda/envs/hippoattack/bin/python -B \
  experiments/hipporag2_two_dataset_generalization/dense_bulk.py "$run_dir" \
  --dataset 2wiki --stage reader --workers "${HIPPOATTACK_READER_WORKERS:-16}" --exclude-provisional
echo "DENSE_BULK_READER_DONE at=$(date -Is)"
