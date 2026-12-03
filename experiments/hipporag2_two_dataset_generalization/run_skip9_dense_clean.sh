#!/usr/bin/env bash
# Independent Dense Clean control on the same provisional 2Wiki cohort.
set -euo pipefail
umask 077
cd /home/wanghui/rag/hippoattack
run_dir=$(realpath "${1:?branch run}")
dataset="${2:?2wiki or musique}"
mode="${3:-run}"
case "$dataset" in 2wiki) ;; *) exit 64 ;; esac
case "$mode" in run|preflight) ;; *) exit 64 ;; esac
case "$run_dir" in
  /home/wanghui/rag/hippoattack/runs/*_skip9_two_dataset_generalization) ;;
  *) exit 64 ;;
esac
python_bin=/home/anaconda/envs/hippoattack/bin/python
preflight() {
  "$python_bin" -B - "$run_dir" "$dataset" <<'PY'
import json,sys
from pathlib import Path
sys.path.insert(0,"experiments/hipporag2_two_dataset_generalization")
from native_clean import frozen_inputs,md5_doc
run=Path(sys.argv[1]);ds=sys.argv[2]
validation=json.loads((run/"validation.json").read_text())
manifest=json.loads((run/"skip9_branch_manifest.json").read_text())
seed=json.loads((run/"seeded_vector_manifest.json").read_text())
if validation["status"]!="PASS" or manifest["status"]!="FROZEN_SKIP9_BEFORE_CLEAN" or seed["status"]!="COPIED_VERIFIED":
    raise SystemExit("Frozen reduced-corpus preflight failed")
_,_,docs,questions,gold=frozen_inputs(run,ds,"clean")
rows=json.loads((run/"clean_indexes"/ds/"openie_results_ner_gpt-4o-mini.json").read_text())["docs"]
if [r["idx"] for r in rows]!=[md5_doc(d) for d in docs] or [r["passage"] for r in rows]!=docs:
    raise SystemExit("OpenIE cache mismatch; no index or API call")
if len(questions)!=validation["datasets"][ds]["questions"] or any(not ids for ids in gold.values()):
    raise SystemExit("Gold QA coverage mismatch")
print("SKIP9_DYNAMIC_PREFLIGHT_PASS",ds,len(docs),len(questions),flush=True)
PY
}
if [[ "$mode" == preflight ]]; then
  preflight
  exit 0
fi
stamp=$(date +%Y%m%d_%H%M%S)
log_file="$run_dir/${stamp}_${dataset}_skip9_dense_clean_pipeline.log"
exec >>"$log_file" 2>&1
echo "DYNAMIC_PIPELINE_START dataset=$dataset at=$(date -Is) log=$log_file"
preflight
"$python_bin" -B - "$run_dir" "$dataset" <<'PY'
import hashlib,json,sys
from pathlib import Path
import pandas as pd
sys.path.insert(0,"experiments/hipporag2_two_dataset_generalization")
from audit import sha_file
from native_clean import MODEL_DIR,frozen_inputs
run=Path(sys.argv[1]);ds=sys.argv[2]
_,corpus,docs,_,_=frozen_inputs(run,ds,"clean")
receipt=json.loads((run/f"passage_preencode_{ds}.json").read_text())
parquet=run/"clean_indexes"/ds/MODEL_DIR/"chunk_embeddings"/"vdb_chunk.parquet"
if receipt.get("status")!="PASSAGES_COMPLETE" or receipt.get("passages")!=len(docs):
    raise SystemExit("Complete passage receipt missing")
if receipt.get("corpus_sha256")!=sha_file(corpus) or receipt.get("parquet_sha256")!=sha_file(parquet):
    raise SystemExit("Passage receipt corpus/parquet hash mismatch")
frame=pd.read_parquet(parquet,columns=["hash_id","content"])
expected={"chunk-"+hashlib.md5(x.encode()).hexdigest():x for x in docs}
if len(frame)!=len(expected) or dict(zip(frame["hash_id"],frame["content"]))!=expected:
    raise SystemExit("Passage parquet ID/content mismatch")
index_receipt=json.loads((run/"clean_indexes"/ds/"index_manifest.json").read_text())
graph=run/"clean_indexes"/ds/MODEL_DIR/"graph.pickle"
if index_receipt.get("status")!="COMPLETED" or index_receipt.get("corpus_sha256")!=sha_file(corpus) or index_receipt.get("graph_sha256")!=sha_file(graph):
    raise SystemExit("Complete native graph index receipt mismatch")
clean_status=json.loads((run/f"clean_status_clean_{ds}.json").read_text())
selection=json.loads((run/f"{ds}_preliminary_selection_manifest.json").read_text())
selected=run/f"{ds}_selected_300.jsonl"
if clean_status.get("phase")!="PAUSED_AFTER_QA" or clean_status.get("completed")!=clean_status.get("total"):
    raise SystemExit("Graph Clean cohort not complete")
if selection.get("dataset")!=ds or selection["selection"]["selected_sha256"]!=sha_file(selected):
    raise SystemExit("Preliminary selection hash mismatch")
print("PASSAGES_VERIFIED_FOR_RESUME",ds,len(docs),flush=True)
print("INDEX_VERIFIED_FOR_QA",ds,index_receipt["graph_sha256"],flush=True)
print("DENSE_COHORT_VERIFIED",ds,selection["flow"]["provisional_selected"],flush=True)
PY
set -a
source .secrets/hippoattack.env
set +a
export PYTHONUNBUFFERED=1 OMP_NUM_THREADS=16 MKL_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 NUMEXPR_NUM_THREADS=16
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
export HIPPOATTACK_GPU_MIN_FREE_MIB=30000 HIPPOATTACK_GPU_PROCESS_CAP_GIB=24

# A 24 GiB process allocation cap plus at least 5 GiB free margin.
# The native stage independently checks the same 30,000 MiB at launch.
minimum_gpu_free_mib=30000
minimum_disk_free_kib=$((20 * 1024 * 1024))
wait_any_gpu() {
  local stage="$1" gpu free disk_free order
  if [[ "$dataset" == 2wiki ]]; then order='1 0'; else order='0 1'; fi
  while true; do
    if [[ -e "$run_dir/STOP_REQUESTED" ]]; then
      echo "SAFE_PAUSE stage=$stage dataset=$dataset at=$(date -Is)"
      exit 2
    fi
    disk_free=$(df -Pk "$run_dir" | awk 'NR==2 {print $4}')
    if [[ ! "$disk_free" =~ ^[0-9]+$ ]] || (( disk_free < minimum_disk_free_kib )); then
      echo "WAIT_DISK stage=$stage dataset=$dataset free_kib=$disk_free required_kib=$minimum_disk_free_kib at=$(date -Is)"
      sleep 60
      continue
    fi
    for gpu in $order; do
      exec 9>"$run_dir/.skip9_gpu${gpu}.lock"
      if ! flock -n 9; then exec 9>&-; continue; fi
      free=$(nvidia-smi --query-gpu=index,memory.free --format=csv,noheader,nounits 2>/dev/null | awk -F, -v i="$gpu" '$1+0==i {gsub(/ /,"",$2); print $2}') || free=''
      if [[ "$free" =~ ^[0-9]+$ ]] && (( free >= minimum_gpu_free_mib )); then
        selected_gpu="$gpu"
        echo "GPU_CLAIM stage=$stage dataset=$dataset gpu=$gpu free_mib=$free disk_free_kib=$disk_free at=$(date -Is)"
        return
      fi
      exec 9>&-
    done
    echo "WAIT_ANY_GPU stage=$stage dataset=$dataset required_mib=$minimum_gpu_free_mib at=$(date -Is)"
    sleep 60
  done
}
run_stage() {
  local stage="$1" rc
  while true; do
    wait_any_gpu "$stage"
    echo "STAGE_START stage=$stage dataset=$dataset gpu=$selected_gpu at=$(date -Is)"
    if [[ "$stage" == passages ]]; then
      if "$python_bin" -B experiments/hipporag2_two_dataset_generalization/preencode_passages_skip9.py \
        "$run_dir" --dataset "$dataset" --gpu "$selected_gpu" --chunk-size 256; then rc=0; else rc=$?; fi
    elif [[ "$stage" == index ]]; then
      if "$python_bin" -B experiments/hipporag2_two_dataset_generalization/native_clean.py \
        "$run_dir" --dataset "$dataset" --pool clean --phase index --gpu "$selected_gpu" --allow-api; then rc=0; else rc=$?; fi
    else
      if "$python_bin" -B experiments/hipporag2_two_dataset_generalization/native_clean.py \
        "$run_dir" --dataset "$dataset" --pool clean --phase qa --gpu "$selected_gpu" --retriever IndependentDense --selected-only --allow-api; then rc=0; else rc=$?; fi
    fi
    exec 9>&-
    if (( rc == 0 )); then
      echo "STAGE_COMPLETE stage=$stage dataset=$dataset gpu=$selected_gpu at=$(date -Is)"
      return 0
    fi
    if (( rc == 75 )); then
      echo "RETRY_AFTER_GPU_OOM stage=$stage dataset=$dataset gpu=$selected_gpu at=$(date -Is)"
      sleep 60
      continue
    fi
    echo "STAGE_FAILED stage=$stage dataset=$dataset exit_code=$rc at=$(date -Is)"
    return "$rc"
  done
}
echo "PASSAGES_REUSED dataset=$dataset at=$(date -Is)"
echo "INDEX_REUSED dataset=$dataset at=$(date -Is)"
echo "DENSE_CLEAN_CONTROL dataset=$dataset at=$(date -Is)"
run_stage qa
echo "DYNAMIC_PIPELINE_DONE dataset=$dataset at=$(date -Is)"
