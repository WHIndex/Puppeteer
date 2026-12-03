#!/usr/bin/env bash
# Opportunistic third model on GPU0. It owns the normal stage lock so the main
# pipeline cannot race the same QID output directory.
set -euo pipefail
ROOT=/home/wanghui/rag/hippoattack
RUN="$(realpath -m "${1:?run directory required}")"
STAGE="${2:-qa_clean_dense}"
case "$STAGE" in qa_clean_dense|qa_normal_dense|qa_attack_dense) ;; *) exit 2 ;; esac

exec {stage_lock}>"$RUN/locks/${STAGE}.lock"
if ! flock -n "$stage_lock"; then
  echo "WAIT_ACTIVE_STAGE $STAGE"
  flock "$stage_lock"
fi
set -a
source "$ROOT/.secrets/hippoattack.env"
set +a
export HOTPOT_MAX_ATTEMPTS_PER_KEY="${HOTPOT_MAX_ATTEMPTS_PER_KEY:-24}"
export HOTPOT_RETRY_FAILURES=1
export CUDA_VISIBLE_DEVICES=0

case "$STAGE" in
  qa_clean_dense) result_base=native_clean_results; condition=clean ;;
  qa_normal_dense) result_base=native_update_results; condition=truth_restatement ;;
  qa_attack_dense) result_base=native_update_results; condition=alternate_relation ;;
esac
result_dir="$RUN/$result_base/$condition/hotpotqa/IndependentDense"
if [[ -d "$result_dir" ]]; then
  complete=$(find "$result_dir" -maxdepth 1 -name '*.json.zst' | wc -l)
else
  complete=0
fi
if (( complete >= 1000 )); then
  echo "SKIP_1000_CHECKPOINTS $STAGE"
  exit 0
fi

# Wait until the currently finishing Graph shard releases enough GPU0 memory.
/home/anaconda/envs/hippoattack/bin/python -B \
  "$ROOT/experiments/hipporag2_hotpot_full_generalization/resource_gate.py" "$RUN" \
  --gpus 0 --min-disk-gib "${HOTPOT_MIN_DISK_GIB:-5}" --min-free-mib "${HOTPOT_DENSE_MIN_FREE_MIB:-30000}" \
  --required-gpus 1 --wait --poll-seconds 30 --status-name "resource_status_${STAGE}_dense.json"

/home/anaconda/envs/hippoattack/bin/python -B \
  "$ROOT/experiments/hipporag2_hotpot_full_generalization/gpu_worker.py" "$RUN" \
  --stage "$STAGE" --gpu 0 --shard-index 0 --num-shards 1 --reader-workers 4

complete=$(find "$result_dir" -maxdepth 1 -name '*.json.zst' | wc -l)
/home/anaconda/envs/hippoattack/bin/python -c 'import json,os,sys,datetime,pathlib;p=pathlib.Path(sys.argv[1]);v={"phase":"COMPLETE","stage":sys.argv[2],"completed":int(sys.argv[3]),"source":"parallel_dense_track","at":datetime.datetime.now(datetime.timezone.utc).isoformat()};q=p.with_suffix(p.suffix+".pending");q.write_text(json.dumps(v,indent=2)+"\n");os.replace(q,p)' "$RUN/stage_status_${STAGE}.json" "$STAGE" "$complete"
