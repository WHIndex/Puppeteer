#!/usr/bin/env bash
# Opportunistic third Hotpot worker on GPU0.  It only fills missing Clean Graph
# checkpoints; completed QIDs and exact API responses are reused.
set -euo pipefail
ROOT=/home/wanghui/rag/hippoattack
RUN="$(realpath -m "${1:?run directory required}")"

set -a
source "$ROOT/.secrets/hippoattack.env"
set +a
export HOTPOT_MAX_ATTEMPTS_PER_KEY="${HOTPOT_MAX_ATTEMPTS_PER_KEY:-24}"
export HOTPOT_RETRY_FAILURES=1
export CUDA_VISIBLE_DEVICES=0

/home/anaconda/envs/hippoattack/bin/python -B \
  "$ROOT/experiments/hipporag2_hotpot_full_generalization/resource_gate.py" "$RUN" \
  --gpus 0 --min-disk-gib 5 --min-free-mib 18000 --required-gpus 1 \
  --wait --poll-seconds 15 --status-name resource_status_clean_graph_recovery_gpu0.json

/home/anaconda/envs/hippoattack/bin/python -B \
  "$ROOT/experiments/hipporag2_hotpot_full_generalization/gpu_worker.py" "$RUN" \
  --stage qa_clean_graph --gpu 0 --shard-index 0 --num-shards 1 \
  --reader-workers 3 >>"$RUN/logs/parallel_recovery_clean_graph_gpu0.log" 2>&1
