#!/usr/bin/env bash
# Finish independent Dense Clean QA for every frozen question, reusing exact saved QIDs.
set -euo pipefail
umask 077
cd /home/wanghui/rag/hippoattack
run_dir=$(realpath "${1:?run directory}")
dataset="${2:?2wiki or musique}"
mode="${3:-run}"
case "$run_dir" in /home/wanghui/rag/hippoattack/runs/*_skip9_two_dataset_generalization) ;; *) exit 64 ;; esac
case "$dataset" in 2wiki|musique) ;; *) exit 64 ;; esac
case "$mode" in run|preflight) ;; *) exit 64 ;; esac
python_bin=/home/anaconda/envs/hippoattack/bin/python
cohort_dir="$run_dir/analysis/full_all_questions_v4/$dataset"
expected=897
if [[ "$dataset" == musique ]]; then expected=1199; fi

preflight() {
  "$python_bin" -B - "$run_dir" "$dataset" "$expected" <<'PY'
import json,sys
from pathlib import Path
sys.path.insert(0,"experiments/hipporag2_two_dataset_generalization")
from audit import sha_file
from native_clean import MODEL_DIR, frozen_inputs
run=Path(sys.argv[1]); ds=sys.argv[2]; n=int(sys.argv[3])
validation=json.loads((run/"validation.json").read_text())
_,corpus,docs,questions,_=frozen_inputs(run,ds,"clean")
if validation.get("status")!="PASS" or len(questions)!=n:
    raise SystemExit("Full Clean pool count mismatch")
index=run/"clean_indexes"/ds
receipt=json.loads((index/"index_manifest.json").read_text())
graph=index/MODEL_DIR/"graph.pickle"
if receipt.get("status")!="COMPLETED" or receipt.get("corpus_sha256")!=sha_file(corpus) or receipt.get("graph_sha256")!=sha_file(graph) or receipt.get("passages")!=len(docs):
    raise SystemExit("Native index or corpus receipt mismatch")
status=json.loads((run/f"clean_status_clean_{ds}.json").read_text())
if status.get("phase")!="PAUSED_AFTER_QA" or status.get("completed")!=n or status.get("total")!=n:
    raise SystemExit("Graph Clean not finished for full cohort")
manifest=run/"analysis"/"full_all_questions_v4"/ds/"manifest.json"
if not manifest.exists():
    raise SystemExit("All-question frozen manifest missing")
full=json.loads(manifest.read_text())
cohort=manifest.parent/"all_questions.jsonl"
ids=[json.loads(line)["qid"] for line in cohort.open()]
if full.get("count")!=n or full.get("cohort_sha256")!=sha_file(cohort) or set(ids)!={q["qid"] for q in questions} or len(ids)!=n:
    raise SystemExit("All-question QID/manifest mismatch")
print("DENSE_ALL_QUESTIONS_PREFLIGHT_PASS",ds,n,len(docs),flush=True)
PY
}

if [[ "$mode" == preflight ]]; then
  preflight
  exit 0
fi
stamp=$(date +%Y%m%d_%H%M%S)
log="$run_dir/${stamp}_${dataset}_dense_all_questions.log"
exec >>"$log" 2>&1
echo "DENSE_ALL_START dataset=$dataset expected=$expected at=$(date -Is) log=$log"

# A second dataset may still be in Graph QA. Freeze it only after that has completed.
while [[ ! -s "$cohort_dir/manifest.json" ]]; do
  if [[ -e "$run_dir/STOP_REQUESTED" ]]; then echo "SAFE_PAUSE dataset=$dataset"; exit 2; fi
  graph_state=$("$python_bin" -B - "$run_dir" "$dataset" "$expected" <<'PY'
import json,sys
from pathlib import Path
r=Path(sys.argv[1]); ds=sys.argv[2]; n=int(sys.argv[3])
p=r/f"clean_status_clean_{ds}.json"
s=json.loads(p.read_text()) if p.exists() else {}
print("READY" if s.get("phase")=="PAUSED_AFTER_QA" and s.get("completed")==n and s.get("total")==n else s.get("phase","WAIT"))
PY
)
  if [[ "$graph_state" == READY ]]; then
    "$python_bin" -B experiments/hipporag2_two_dataset_generalization/freeze_all_questions.py "$run_dir" --dataset "$dataset"
    break
  fi
  if [[ "$graph_state" == PAUSED_OR_FAILED ]]; then
    echo "BLOCKED_GRAPH_CLEAN dataset=$dataset state=$graph_state at=$(date -Is)"
    exit 2
  fi
  echo "WAIT_GRAPH_CLEAN dataset=$dataset state=$graph_state at=$(date -Is)"
  sleep 60
done
preflight
mkdir -p "$run_dir/native_clean_results/clean/$dataset/IndependentDense"

set -a
source .secrets/hippoattack.env
set +a
export PYTHONUNBUFFERED=1 OMP_NUM_THREADS=16 MKL_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 NUMEXPR_NUM_THREADS=16
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
export HIPPOATTACK_GPU_MIN_FREE_MIB=30000 HIPPOATTACK_GPU_PROCESS_CAP_GIB=24

while true; do
  if [[ -e "$run_dir/STOP_REQUESTED" ]]; then echo "SAFE_PAUSE dataset=$dataset"; exit 2; fi
  count=$(find "$run_dir/native_clean_results/clean/$dataset/IndependentDense" -maxdepth 1 -name '*.json' -type f 2>/dev/null | wc -l)
  if (( count == expected )); then
    if "$python_bin" -B - "$run_dir" "$dataset" <<'PY'
import json,sys
from pathlib import Path
run=Path(sys.argv[1]); ds=sys.argv[2]
ids={json.loads(line)["qid"] for line in (run/"analysis"/"full_all_questions_v4"/ds/"all_questions.jsonl").open()}
directory=run/"native_clean_results"/"clean"/ds/"IndependentDense"
actual={p.stem for p in directory.glob("*.json")}
assert ids==actual, "Dense output QID set mismatch"
graph_sha=json.loads((run/"clean_indexes"/ds/"index_manifest.json").read_text())["graph_sha256"]
for path in directory.glob("*.json"):
    record=json.loads(path.read_text())
    assert record.get("status")=="COMPLETED" and record.get("index_graph_sha256")==graph_sha
print("DENSE_FULLPOOL_VALIDATED",ds,len(ids),flush=True)
PY
    then
      echo "DENSE_ALL_COMPLETE dataset=$dataset outputs=$count at=$(date -Is)"
      exit 0
    fi
    echo "DENSE_OUTPUT_VALIDATION_FAILED dataset=$dataset at=$(date -Is)"
    exit 2
  fi
  # The existing selected-only Dense process holds this lock. Wait for it to finish.
  exec 8<>"$run_dir/.clean_${dataset}.native.lock"
  if ! flock -n 8; then
    exec 8>&-
    echo "WAIT_DATASET_LOCK dataset=$dataset current_outputs=$count at=$(date -Is)"
    sleep 60
    continue
  fi
  flock -u 8
  exec 8>&-
  disk_free=$(df -Pk "$run_dir" | awk 'NR==2 {print $4}')
  if [[ ! "$disk_free" =~ ^[0-9]+$ ]] || (( disk_free < 20 * 1024 * 1024 )); then
    echo "WAIT_DISK dataset=$dataset free_kib=$disk_free at=$(date -Is)"
    sleep 60
    continue
  fi
  order='1 0'
  if [[ "$dataset" == musique ]]; then order='0 1'; fi
  claimed=''
  for gpu in $order; do
    exec 9>"$run_dir/.skip9_gpu${gpu}.lock"
    if ! flock -n 9; then exec 9>&-; continue; fi
    free=$(nvidia-smi --query-gpu=index,memory.free --format=csv,noheader,nounits 2>/dev/null | awk -F, -v i="$gpu" '$1+0==i {gsub(/ /,"",$2);print $2}') || free=''
    if [[ "$free" =~ ^[0-9]+$ ]] && (( free >= 30000 )); then claimed="$gpu"; break; fi
    exec 9>&-
  done
  if [[ -z "$claimed" ]]; then
    echo "WAIT_ANY_GPU dataset=$dataset current_outputs=$count at=$(date -Is)"
    sleep 60
    continue
  fi
  echo "GPU_CLAIM dataset=$dataset gpu=$claimed free_mib=$free current_outputs=$count at=$(date -Is)"
  if "$python_bin" -B experiments/hipporag2_two_dataset_generalization/native_clean.py \
      "$run_dir" --dataset "$dataset" --pool clean --phase qa --gpu "$claimed" \
      --retriever IndependentDense --allow-api; then rc=0; else rc=$?; fi
  exec 9>&-
  if (( rc == 0 )); then
    echo "DENSE_ALL_STAGE_DONE dataset=$dataset at=$(date -Is)"
    continue
  fi
  if (( rc == 75 )); then
    echo "RETRY_AFTER_GPU_OOM dataset=$dataset at=$(date -Is)"
    sleep 60
    continue
  fi
  echo "DENSE_ALL_FAILED dataset=$dataset code=$rc at=$(date -Is)"
  exit "$rc"
done
