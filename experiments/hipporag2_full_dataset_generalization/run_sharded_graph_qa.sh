#!/usr/bin/env bash
# Split one Graph QA condition into two disjoint, resumable QID shards.
set -euo pipefail
cd /home/wanghui/rag/hippoattack
dataset="${1:?dataset required}"
condition="${2:?condition required}"
gpu_a="${3:?first GPU required}"
gpu_b="${4:?second GPU required}"
case "$dataset" in 2wiki|musique) ;; *) exit 2 ;; esac
case "$condition" in truth_restatement|alternate_relation) ;; *) exit 2 ;; esac
case "$gpu_a:$gpu_b" in 0:1|1:0) ;; *) exit 2 ;; esac

run="$PWD/runs/20261120_105508_hipporag2_full_dataset_generalization"
code=experiments/hipporag2_full_dataset_generalization
python_bin=/home/anaconda/envs/hippoattack/bin/python
mkdir -p "$run/logs" "$run/gpu_locks"
log="$run/logs/$(date +%Y%m%d_%H%M%S)_${dataset}_${condition}_sharded_graph_qa.log"
exec >>"$log" 2>&1
echo "SHARDED_GRAPH_QA_LOG $log"
source .secrets/hippoattack_apilio.env
export PYTHONUNBUFFERED=1 OMP_NUM_THREADS=16 MKL_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 NUMEXPR_NUM_THREADS=16

exec {stage_fd}>"$run/stage_${dataset}_${condition}_qa_Graph.lock"
flock "$stage_fd"
test -s "$run/${condition}_indexes/$dataset/index_manifest.json"
status="$run/native_qa_status_${condition}_${dataset}_Graph.json"
if [[ -s "$status" ]]; then
  phase="$("$python_bin" -B -c 'import json,sys; print(json.load(open(sys.argv[1])).get("phase", ""))' "$status")"
  if [[ "$phase" == COMPLETE || "$phase" == COMPLETE_WITH_TECHNICAL_FAILURES ]]; then
    echo "SHARDED_GRAPH_QA_ALREADY_COMPLETE $dataset $condition"
    exit 0
  fi
fi

while [[ ! -e "$run/STOP_REQUESTED" ]]; do
  free_a="$(nvidia-smi -i "$gpu_a" --query-gpu=memory.free --format=csv,noheader,nounits | tr -d ' ')"
  free_b="$(nvidia-smi -i "$gpu_b" --query-gpu=memory.free --format=csv,noheader,nounits | tr -d ' ')"
  if (( free_a >= 20480 && free_b >= 20480 )); then break; fi
  echo "SHARDED_GRAPH_QA_WAIT $dataset $condition gpu${gpu_a}=$free_a gpu${gpu_b}=$free_b $(date --iso-8601=seconds)"
  sleep 20
done
[[ ! -e "$run/STOP_REQUESTED" ]] || exit 2

exec {slot_a}>"$run/gpu_locks/gpu${gpu_a}_shard_slot.lock"
exec {slot_b}>"$run/gpu_locks/gpu${gpu_b}_shard_slot.lock"
flock "$slot_a"
flock "$slot_b"
shard_log_a="$run/logs/$(date +%Y%m%d_%H%M%S)_${dataset}_${condition}_graph_shard0_gpu${gpu_a}.log"
shard_log_b="$run/logs/$(date +%Y%m%d_%H%M%S)_${dataset}_${condition}_graph_shard1_gpu${gpu_b}.log"
echo "SHARDED_GRAPH_QA_START $dataset $condition gpu_a=$gpu_a gpu_b=$gpu_b $(date --iso-8601=seconds)"
"$python_bin" -B "$code/native_parallel_qa.py" "$run" --dataset "$dataset" \
  --condition "$condition" --retriever Graph --gpu "$gpu_a" --reader-workers 24 \
  --shard-index 0 --num-shards 2 >>"$shard_log_a" 2>&1 &
pid_a=$!
"$python_bin" -B "$code/native_parallel_qa.py" "$run" --dataset "$dataset" \
  --condition "$condition" --retriever Graph --gpu "$gpu_b" --reader-workers 24 \
  --shard-index 1 --num-shards 2 >>"$shard_log_b" 2>&1 &
pid_b=$!
set +e
wait "$pid_a"; rc_a=$?
wait "$pid_b"; rc_b=$?
set -e
if (( rc_a != 0 || rc_b != 0 )); then
  echo "SHARDED_GRAPH_QA_FAILED $dataset $condition rc_a=$rc_a rc_b=$rc_b" >&2
  exit 1
fi
"$python_bin" -B "$code/merge_qa_shards.py" "$run" --dataset "$dataset" \
  --condition "$condition" --retriever Graph --num-shards 2
echo "SHARDED_GRAPH_QA_COMPLETE $dataset $condition $(date --iso-8601=seconds)"
