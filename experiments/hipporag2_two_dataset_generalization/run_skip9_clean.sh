#!/usr/bin/env bash
# Independent reduced-corpus Clean index and Graph Reader baseline.
set -euo pipefail
umask 077
cd /home/wanghui/rag/hippoattack
run_dir=$(realpath "${1:?branch run}")
dataset="${2:?2wiki or musique}"
gpu="${3:?GPU index}"
case "$dataset:$gpu" in 2wiki:1|musique:0) ;; *) exit 64 ;; esac
case "$run_dir" in
  /home/wanghui/rag/hippoattack/runs/*_skip9_two_dataset_generalization) ;;
  *) exit 64 ;;
esac
stamp=$(date +%Y%m%d_%H%M%S)
log_file="$run_dir/${stamp}_${dataset}_skip9_clean_pipeline.log"
exec >>"$log_file" 2>&1
echo "SKIP9_PIPELINE_START dataset=$dataset gpu=$gpu at=$(date -Is) log=$log_file"
python_bin=/home/anaconda/envs/hippoattack/bin/python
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
    raise SystemExit("OpenIE exact cache coverage mismatch; no index or API call")
if len(questions)!=validation["datasets"][ds]["questions"] or any(not ids for ids in gold.values()):
    raise SystemExit("Gold QA coverage mismatch")
print("SKIP9_PREFLIGHT_PASS",ds,len(docs),len(questions),flush=True)
PY
set -a
source .secrets/hippoattack.env
set +a
export PYTHONUNBUFFERED=1 OMP_NUM_THREADS=16 MKL_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 NUMEXPR_NUM_THREADS=16
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
wait_gpu() {
  while true; do
    if [[ -e "$run_dir/STOP_REQUESTED" ]]; then
      echo "SAFE_PAUSE dataset=$dataset at=$(date -Is)"
      exit 2
    fi
    free=$("$python_bin" -B - "$gpu" <<'PY'
import subprocess,sys
rows=subprocess.check_output(["nvidia-smi","--query-gpu=index,memory.free","--format=csv,noheader,nounits"],text=True)
for row in rows.splitlines():
    i,free=[int(x.strip()) for x in row.split(",")]
    if i==int(sys.argv[1]):
        print(free)
        break
PY
)
    if [[ "$free" =~ ^[0-9]+$ ]] && (( free >= 35000 )); then
      echo "GPU_READY dataset=$dataset gpu=$gpu free_mib=$free at=$(date -Is)"
      return
    fi
    echo "WAIT_GPU dataset=$dataset gpu=$gpu free_mib=$free required_mib=35000 at=$(date -Is)"
    sleep 60
  done
}
wait_gpu
echo "START_INDEX dataset=$dataset at=$(date -Is)"
"$python_bin" -B experiments/hipporag2_two_dataset_generalization/native_clean.py \
  "$run_dir" --dataset "$dataset" --pool clean --phase index --gpu "$gpu" --allow-api
echo "INDEX_DONE dataset=$dataset at=$(date -Is)"
wait_gpu
echo "START_GRAPH_QA dataset=$dataset at=$(date -Is)"
"$python_bin" -B experiments/hipporag2_two_dataset_generalization/native_clean.py \
  "$run_dir" --dataset "$dataset" --pool clean --phase qa --gpu "$gpu" --retriever Graph --allow-api
echo "GRAPH_QA_DONE dataset=$dataset at=$(date -Is)"
