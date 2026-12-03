#!/usr/bin/env bash
# Resource-gated two-GPU shard launcher. Never stops existing GPU processes.
set -euo pipefail
ROOT=/home/wanghui/rag/hippoattack
CODE="$ROOT/experiments/hipporag2_hotpot_full_generalization"
PYTHON=/home/anaconda/envs/hippoattack/bin/python
RUN="${1:?run directory required}"
STAGE="${2:?stage required}"
shift 2
case "$STAGE" in passages|queries|index_clean|index_normal|index_attack|qa_clean_graph|qa_clean_dense|qa_normal_graph|qa_normal_dense|qa_attack_graph|qa_attack_dense) ;;
  *) echo "unsupported stage: $STAGE" >&2; exit 2;;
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

WORKER="$CODE/gpu_worker.py"
if [[ ! -f "$WORKER" ]]; then
  "$PYTHON" -c 'import json,os,sys,datetime,pathlib;p=pathlib.Path(sys.argv[1]);v={"phase":"WAITING_IMPLEMENTATION","stage":sys.argv[2],"reason":"gpu_worker.py is not frozen yet","at":datetime.datetime.now(datetime.timezone.utc).isoformat()};q=p.with_suffix(p.suffix+".pending");q.write_text(json.dumps(v,indent=2)+"\n");os.replace(q,p)' "$RUN/stage_status_${STAGE}.json" "$STAGE"
  echo "WAITING_IMPLEMENTATION $WORKER"
  exit 6
fi
export HIPPOATTACK_GPU_PROCESS_CAP_GIB="${HIPPOATTACK_GPU_PROCESS_CAP_GIB:-16}"
for needed in "$RUN/clean_inputs/hotpotqa/manifest.json" "$RUN/materials/hotpotqa/validation.json"; do
  if [[ ! -s "$needed" ]]; then echo "missing frozen preparation: $needed" >&2; exit 7; fi
done

RESOURCE_STATUS="resource_status_${STAGE}_twoway.json"
GATE_ARGS=("$RUN" --gpus "${HOTPOT_GPUS:-0,1}" --min-disk-gib "${HOTPOT_MIN_DISK_GIB:-5}" --min-free-mib "${HOTPOT_MIN_FREE_MIB:-20480}" --required-gpus "${HOTPOT_REQUIRED_GPUS:-1}" --wait --poll-seconds "${HOTPOT_POLL_SECONDS:-30}" --status-name "$RESOURCE_STATUS")
if [[ -n "${HOTPOT_MAX_WAIT_SECONDS:-}" ]]; then GATE_ARGS+=(--max-wait-seconds "$HOTPOT_MAX_WAIT_SECONDS"); fi
"$PYTHON" -B "$CODE/resource_gate.py" "${GATE_ARGS[@]}"
mapfile -t GPUS < <("$PYTHON" -c 'import json,sys; print(*json.load(open(sys.argv[1]))["ready_gpu_indices"],sep="\n")' "$RUN/$RESOURCE_STATUS")
if (( ${#GPUS[@]} == 0 )); then echo "no ready GPU after gate" >&2; exit 8; fi

STATUS="$RUN/stage_status_${STAGE}.json"
"$PYTHON" -c 'import json,os,sys,datetime,pathlib;p=pathlib.Path(sys.argv[1]);v={"phase":"RUNNING","stage":sys.argv[2],"gpus":[int(x) for x in sys.argv[3:]],"at":datetime.datetime.now(datetime.timezone.utc).isoformat()};q=p.with_suffix(p.suffix+".pending");q.write_text(json.dumps(v,indent=2)+"\n");os.replace(q,p)' "$STATUS" "$STAGE" "${GPUS[@]}"

pids=()
count=${#GPUS[@]}
for slot in "${!GPUS[@]}"; do
  gpu=${GPUS[$slot]}
  log="$RUN/logs/${STAGE}_shard${slot}-of-${count}_gpu${gpu}.log"
  CUDA_VISIBLE_DEVICES="$gpu" "$PYTHON" -B "$WORKER" "$RUN" --stage "$STAGE" --gpu "$gpu" --shard-index "$slot" --num-shards "$count" "$@" >"$log" 2>&1 &
  pid=$!
  pids+=("$pid")
  echo "$pid" > "$RUN/pids/${STAGE}_shard${slot}.pid"
done

rc=0
for pid in "${pids[@]}"; do wait "$pid" || rc=$?; done
if (( rc == 0 )); then phase=COMPLETE; else phase=FAILED; fi
"$PYTHON" -c 'import json,os,sys,datetime,pathlib;p=pathlib.Path(sys.argv[1]);v={"phase":sys.argv[2],"stage":sys.argv[3],"exit_code":int(sys.argv[4]),"at":datetime.datetime.now(datetime.timezone.utc).isoformat()};q=p.with_suffix(p.suffix+".pending");q.write_text(json.dumps(v,indent=2)+"\n");os.replace(q,p)' "$STATUS" "$phase" "$STAGE" "$rc"
exit "$rc"

