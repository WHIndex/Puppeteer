#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
run_dir=${1:?run directory}
dataset=${2:?dataset}
gpu=${3:?gpu index}
minimum_free_mib=${4:-35000}
memory_cap_gib=${5:-24}
while true; do
  if [[ -f "$run_dir/STOP_REQUESTED" ]]; then
    echo "SAFE_PAUSE dataset=$dataset gpu=$gpu"
    exit 2
  fi
  free=$(/home/anaconda/envs/hippoattack/bin/python -B - "$gpu" <<'PY'
import subprocess,sys
rows=subprocess.check_output(['nvidia-smi','--query-gpu=index,memory.free','--format=csv,noheader,nounits'],text=True)
for row in rows.splitlines():
    index,memory=(int(x.strip()) for x in row.split(','))
    if index==int(sys.argv[1]):
        print(memory)
        break
PY
)
  if (( free >= minimum_free_mib )); then
    echo "GPU_READY dataset=$dataset gpu=$gpu free_mib=$free at=$(date -Is)"
    break
  fi
  echo "WAIT_GPU dataset=$dataset gpu=$gpu free_mib=$free at=$(date -Is)"
  sleep 60
done
exec bash experiments/hipporag2_two_dataset_generalization/run_early_gpu.sh "$run_dir" --dataset "$dataset" --gpu "$gpu" --min-free-mib "$minimum_free_mib" --memory-cap-gib "$memory_cap_gib"
