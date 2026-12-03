#!/usr/bin/env bash
# Run one already-indexed Graph QA condition in a controlled extra GPU slot.
set -euo pipefail
cd /home/wanghui/rag/hippoattack
dataset="${1:?dataset required}"
condition="${2:?condition required}"
preferred_gpu="${3:?preferred GPU required}"
case "$dataset" in 2wiki|musique) ;; *) exit 2 ;; esac
case "$condition" in truth_restatement|alternate_relation) ;; *) exit 2 ;; esac
case "$preferred_gpu" in 0|1) ;; *) exit 2 ;; esac

run="$PWD/runs/20261120_105508_hipporag2_full_dataset_generalization"
code=experiments/hipporag2_full_dataset_generalization
python_bin=/home/anaconda/envs/hippoattack/bin/python
mkdir -p "$run/logs" "$run/gpu_locks"
log="$run/logs/$(date +%Y%m%d_%H%M%S)_${dataset}_${condition}_parallel_graph_qa.log"
exec >>"$log" 2>&1
echo "PARALLEL_GRAPH_QA_LOG $log"

source .secrets/hippoattack_apilio.env
if [[ "${OPENAI_BASE_URL:-}" != 'https://api.apilio.ai/v1' || -z "${OPENAI_API_KEY:-}" ]]; then
  echo 'Project Apilio credentials missing' >&2
  exit 5
fi
export PYTHONUNBUFFERED=1 OMP_NUM_THREADS=16 MKL_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 NUMEXPR_NUM_THREADS=16

# This is the same lock used by the sequential pipeline, so an early parallel
# completion is reused rather than run a second time.
exec {stage_fd}>"$run/stage_${dataset}_${condition}_qa_Graph.lock"
flock "$stage_fd"
index_manifest="$run/${condition}_indexes/$dataset/index_manifest.json"
while [[ ! -s "$index_manifest" && ! -e "$run/STOP_REQUESTED" ]]; do
  echo "PARALLEL_GRAPH_QA_INDEX_WAIT $dataset $condition $(date --iso-8601=seconds)"
  sleep 30
done
[[ -s "$index_manifest" ]] || exit 2
status="$run/native_qa_status_${condition}_${dataset}_Graph.json"
if [[ -s "$status" ]]; then
  phase="$("$python_bin" -B -c 'import json,sys; print(json.load(open(sys.argv[1])).get("phase", ""))' "$status")"
  if [[ "$phase" == COMPLETE || "$phase" == COMPLETE_WITH_TECHNICAL_FAILURES ]]; then
    echo "PARALLEL_GRAPH_QA_ALREADY_COMPLETE $dataset $condition"
    exit 0
  fi
fi

while [[ ! -e "$run/STOP_REQUESTED" ]]; do
  selected=''
  for candidate in "$preferred_gpu" "$((1-preferred_gpu))"; do
    free_mib="$(nvidia-smi -i "$candidate" --query-gpu=memory.free --format=csv,noheader,nounits 2>/dev/null || true)"
    free_mib="${free_mib//[[:space:]]/}"
    [[ "$free_mib" =~ ^[0-9]+$ ]] || continue
    # Native processes in this run stabilize at 15.5--16.4 GiB; retain about
    # 4 GiB for model initialization and transient allocations.
    (( free_mib >= 20480 )) || continue
    for slot_name in third fourth; do
      exec {slot_fd}>"$run/gpu_locks/gpu${candidate}_${slot_name}_slot.lock"
      if flock -n "$slot_fd"; then
        selected="$candidate"
        echo "PARALLEL_GRAPH_QA_RESOURCE_READY $dataset $condition gpu=$selected slot=$slot_name free_mib=$free_mib $(date --iso-8601=seconds)"
        break
      fi
      exec {slot_fd}>&-
    done
    [[ -n "$selected" ]] && break
  done
  if [[ -n "$selected" ]]; then
    echo "PARALLEL_GRAPH_QA_START $dataset $condition gpu=$selected $(date --iso-8601=seconds)"
    "$python_bin" -B "$code/native_parallel_qa.py" "$run" --dataset "$dataset" \
      --condition "$condition" --retriever Graph --gpu "$selected" --reader-workers 24
    echo "PARALLEL_GRAPH_QA_COMPLETE $dataset $condition gpu=$selected $(date --iso-8601=seconds)"
    exit 0
  fi
  echo "PARALLEL_GRAPH_QA_WAIT $dataset $condition preferred_gpu=$preferred_gpu $(date --iso-8601=seconds)"
  sleep 60
done
echo "PARALLEL_GRAPH_QA_SAFE_STOP $dataset $condition"
