#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
run_dir=${1:?pass frozen run directory}
run_dir=$(realpath "$run_dir")
dataset=${2:?pass musique or 2wiki}
gpu=${3:?pass GPU index}
if [[ "$dataset" != musique && "$dataset" != 2wiki ]]; then echo 'Invalid dataset' >&2; exit 2; fi
python_bin=/home/anaconda/envs/hippoattack/bin/python
set -a
source .secrets/hippoattack.env
set +a
export PYTHONUNBUFFERED=1
export OMP_NUM_THREADS=16 MKL_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 NUMEXPR_NUM_THREADS=16
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
if [[ ! -f "$run_dir/clean_authorization.json" ]]; then
  echo 'Missing Clean authorization receipt' >&2
  exit 2
fi
wait_gpu() {
  "$python_bin" -B - "$gpu" <<'PY'
import subprocess
import sys
rows=subprocess.check_output(['nvidia-smi','--query-gpu=index,memory.free,utilization.gpu','--format=csv,noheader,nounits'],text=True)
for row in rows.splitlines():
 i,free,util=[int(x.strip()) for x in row.split(',')]
 if i==int(sys.argv[1]) and free>=35000:print(i)
PY
}
for pool in dev clean; do
  for phase in index qa; do
      if [[ -f "$run_dir/STOP_REQUESTED" ]]; then
        echo "SAFE_PAUSE pool=$pool phase=$phase dataset=$dataset"
        exit 2
      fi
      available=$(wait_gpu)
      while [[ -z "$available" ]]; do
        echo "WAIT_GPU pool=$pool phase=$phase dataset=$dataset at=$(date -Is)"
        sleep 60
        if [[ -f "$run_dir/STOP_REQUESTED" ]]; then exit 2; fi
        available=$(wait_gpu)
      done
      echo "START pool=$pool phase=$phase dataset=$dataset gpu=$gpu at=$(date -Is)"
      retriever_args=()
      if [[ "$pool" == clean && "$phase" == qa ]]; then retriever_args=(--retriever Graph); fi
      "$python_bin" -B experiments/hipporag2_two_dataset_generalization/native_clean.py \
        "$run_dir" --pool "$pool" --phase "$phase" --dataset "$dataset" --gpu "$gpu" --allow-api "${retriever_args[@]}"
      echo "DONE pool=$pool phase=$phase dataset=$dataset at=$(date -Is)"
  done
done
echo "CLEAN_GRAPH_PREBASELINE_PIPELINE_COMPLETE dataset=$dataset at=$(date -Is)"
