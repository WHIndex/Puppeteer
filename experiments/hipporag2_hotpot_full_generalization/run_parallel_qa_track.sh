#!/usr/bin/env bash
# Opportunistic, checkpoint-safe QA tracks that coexist with the main pipeline.
set -euo pipefail
ROOT=/home/wanghui/rag/hippoattack
RUN="$(realpath -m "${1:?run directory required}")"
TRACK="${2:?graph or dense track required}"

set -a
source "$ROOT/.secrets/hippoattack.env"
set +a
export HOTPOT_MAX_ATTEMPTS_PER_KEY="${HOTPOT_MAX_ATTEMPTS_PER_KEY:-24}"
export HOTPOT_RETRY_FAILURES=1

case "$TRACK" in
  graph)
    # Two shards: one opportunistic worker on each physical GPU.
    export HOTPOT_GPUS=0,1
    export HOTPOT_REQUIRED_GPUS=2
    export HOTPOT_MIN_FREE_MIB=18000
    for stage in qa_normal_graph qa_attack_graph; do
      bash "$ROOT/experiments/hipporag2_hotpot_full_generalization/run_gpu_stage.sh" \
        "$RUN" "$stage" --reader-workers 6
    done
    ;;
  dense)
    # The first stage owns its lock while waiting for the Clean Graph tail to
    # release GPU0 memory, so the main pipeline cannot race these QIDs.
    for stage in qa_clean_dense qa_normal_dense qa_attack_dense; do
      bash "$ROOT/experiments/hipporag2_hotpot_full_generalization/run_extra_dense_gpu0.sh" \
        "$RUN" "$stage" >>"$RUN/logs/parallel_dense_${stage}.log" 2>&1
    done
    ;;
  *) echo "unsupported track: $TRACK" >&2; exit 2 ;;
esac
