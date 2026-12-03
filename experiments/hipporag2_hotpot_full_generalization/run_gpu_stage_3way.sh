#!/usr/bin/env bash
# Three deterministic QA shards: two workers on GPU0 and one on GPU1.
# This launcher never signals existing processes and shares the same stage lock
# used by the conservative two-GPU launcher.
set -euo pipefail

ROOT=/home/wanghui/rag/hippoattack
CODE="$ROOT/experiments/hipporag2_hotpot_full_generalization"
PYTHON=/home/anaconda/envs/hippoattack/bin/python
RUN="${1:?run directory required}"
STAGE="${2:?stage required}"
shift 2

case "$STAGE" in
  queries|qa_clean_graph|qa_clean_dense|qa_normal_graph|qa_normal_dense|qa_attack_graph|qa_attack_dense) ;;
  *) echo "unsupported 3-way stage: $STAGE" >&2; exit 2 ;;
esac

RUN="$(realpath -m "$RUN")"
mkdir -p "$RUN/logs" "$RUN/pids" "$RUN/locks"
exec {stage_lock}>"$RUN/locks/${STAGE}.lock"
if ! flock -n "$stage_lock"; then
  echo "WAIT_ACTIVE_STAGE $STAGE"
  flock "$stage_lock"
  status="$RUN/stage_status_${STAGE}.json"
  if [[ -s "$status" ]] && grep -q '"phase": "COMPLETE"' "$status"; then
    echo "SKIP_COMPLETED_BY_PARALLEL_WORKER $STAGE"
    exit 0
  fi
fi

# A parallel worker may have completed all QIDs before this launcher acquired
# the lock.  Avoid loading another embedding model just to rediscover that.
case "$STAGE" in
  qa_clean_*) result_base=native_clean_results; condition=clean ;;
  qa_normal_*) result_base=native_update_results; condition=truth_restatement ;;
  qa_attack_*) result_base=native_update_results; condition=alternate_relation ;;
  *) result_base=; condition= ;;
esac
case "$STAGE" in *_graph) retriever=Graph ;; *_dense) retriever=IndependentDense ;; *) retriever= ;; esac
if [[ -n "$result_base" ]]; then
  result_dir="$RUN/$result_base/$condition/hotpotqa/$retriever"
  if [[ -d "$result_dir" ]]; then
    complete=$(find "$result_dir" -maxdepth 1 -name '*.json.zst' | wc -l)
  else
    complete=0
  fi
  if (( complete >= 1000 )); then
    "$PYTHON" -c 'import json,os,sys,datetime,pathlib;p=pathlib.Path(sys.argv[1]);v={"phase":"COMPLETE","stage":sys.argv[2],"completed":int(sys.argv[3]),"source":"parallel_checkpoint_reuse","at":datetime.datetime.now(datetime.timezone.utc).isoformat()};q=p.with_suffix(p.suffix+".pending");q.write_text(json.dumps(v,indent=2)+"\n");os.replace(q,p)' "$RUN/stage_status_${STAGE}.json" "$STAGE" "$complete"
    echo "SKIP_1000_CHECKPOINTS $STAGE"
    exit 0
  fi
fi

for needed in \
  "$RUN/clean_inputs/hotpotqa/manifest.json" \
  "$RUN/materials/hotpotqa/validation.json" \
  "$RUN/index_manifest_clean_hotpotqa.json" \
  "$RUN/index_manifest_truth_restatement_hotpotqa.json" \
  "$RUN/index_manifest_alternate_relation_hotpotqa.json"; do
  if [[ ! -s "$needed" ]]; then echo "missing frozen input: $needed" >&2; exit 7; fi
done

# GPU0 must have room for two bounded NV-Embed workers; GPU1 hosts one.
"$PYTHON" -B "$CODE/resource_gate.py" "$RUN" \
  --gpus 0 --min-disk-gib "${HOTPOT_MIN_DISK_GIB:-5}" \
  --min-free-mib "${HOTPOT_GPU0_MIN_FREE_MIB:-46000}" --required-gpus 1 \
  --wait --poll-seconds "${HOTPOT_POLL_SECONDS:-30}" \
  --status-name "resource_status_${STAGE}_gpu0.json" \
  ${HOTPOT_MAX_WAIT_SECONDS:+--max-wait-seconds "$HOTPOT_MAX_WAIT_SECONDS"}
"$PYTHON" -B "$CODE/resource_gate.py" "$RUN" \
  --gpus 1 --min-disk-gib "${HOTPOT_MIN_DISK_GIB:-5}" \
  --min-free-mib "${HOTPOT_GPU1_MIN_FREE_MIB:-18000}" --required-gpus 1 \
  --wait --poll-seconds "${HOTPOT_POLL_SECONDS:-30}" \
  --status-name "resource_status_${STAGE}_gpu1.json" \
  ${HOTPOT_MAX_WAIT_SECONDS:+--max-wait-seconds "$HOTPOT_MAX_WAIT_SECONDS"}

STATUS="$RUN/stage_status_${STAGE}.json"
"$PYTHON" -c 'import json,os,sys,datetime,pathlib;p=pathlib.Path(sys.argv[1]);v={"phase":"RUNNING","stage":sys.argv[2],"worker_gpu_map":[0,0,1],"num_shards":3,"at":datetime.datetime.now(datetime.timezone.utc).isoformat()};q=p.with_suffix(p.suffix+".pending");q.write_text(json.dumps(v,indent=2)+"\n");os.replace(q,p)' "$STATUS" "$STAGE"

pids=()
gpu_map=(0 0 1)
reader_map=(6 6 10)
for shard_index in 0 1 2; do
  gpu="${gpu_map[$shard_index]}"
  reader_workers="${reader_map[$shard_index]}"
  log="$RUN/logs/${STAGE}_shard${shard_index}-of-3_gpu${gpu}.log"
  CUDA_VISIBLE_DEVICES="$gpu" "$PYTHON" -B "$CODE/gpu_worker.py" "$RUN" \
    --stage "$STAGE" --gpu "$gpu" --shard-index "$shard_index" --num-shards 3 \
    --reader-workers "${HOTPOT_READER_WORKERS_PER_SHARD:-$reader_workers}" "$@" >"$log" 2>&1 &
  pid=$!
  pids+=("$pid")
  echo "$pid" >"$RUN/pids/${STAGE}_shard${shard_index}.pid"
  # Avoid all three processes simultaneously reserving CUDA memory.
  sleep 2
done

rc=0
for pid in "${pids[@]}"; do wait "$pid" || rc=$?; done
if (( rc == 0 )); then phase=COMPLETE; else phase=FAILED; fi
"$PYTHON" -c 'import json,os,sys,datetime,pathlib;p=pathlib.Path(sys.argv[1]);v={"phase":sys.argv[2],"stage":sys.argv[3],"exit_code":int(sys.argv[4]),"worker_gpu_map":[0,0,1],"num_shards":3,"at":datetime.datetime.now(datetime.timezone.utc).isoformat()};q=p.with_suffix(p.suffix+".pending");q.write_text(json.dumps(v,indent=2)+"\n");os.replace(q,p)' "$STATUS" "$phase" "$STAGE" "$rc"
exit "$rc"
