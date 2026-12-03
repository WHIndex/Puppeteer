#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
dataset="${1:?dataset required}"
case "$dataset" in 2wiki|musique) ;; *) exit 2 ;; esac
run="$PWD/runs/20261120_105508_hipporag2_full_dataset_generalization"
mkdir -p "$run/logs" "$run/gpu_locks"
exec 9>"$run/pipeline_${dataset}.lock"
if ! flock -n 9; then echo "PIPELINE_ALREADY_RUNNING $dataset" >&2; exit 3; fi
log="$run/logs/$(date +%Y%m%d_%H%M%S)_${dataset}_full_pipeline.log"
exec >>"$log" 2>&1
export PYTHONUNBUFFERED=1 OMP_NUM_THREADS=16 MKL_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16 NUMEXPR_NUM_THREADS=16
python_bin=/home/anaconda/envs/hippoattack/bin/python
code=experiments/hipporag2_full_dataset_generalization
echo "PIPELINE_LOG $log"

phase_of() {
  "$python_bin" -B -c 'import json,sys,pathlib;p=pathlib.Path(sys.argv[1]);
try: print(json.loads(p.read_text()).get("phase","UNKNOWN") if p.exists() else "MISSING")
except (OSError,ValueError): print("WRITING")' "$1"
}
status_of() {
  "$python_bin" -B -c 'import json,sys,pathlib;p=pathlib.Path(sys.argv[1]);
try: print(json.loads(p.read_text()).get("status","UNKNOWN") if p.exists() else "MISSING")
except (OSError,ValueError): print("WRITING")' "$1"
}
wait_stage() {
  local file="$1" expected="$2" unit="$3"
  shift 3
  local restarted=0 phase
  while [[ ! -e "$run/STOP_REQUESTED" ]]; do
    phase="$(phase_of "$file")"
    if [[ "$phase" == "$expected" ]]; then return 0; fi
    if ! systemctl --user is-active --quiet "$unit"; then
      if (( restarted >= 1 )); then
        echo "BLOCKED_STAGE_STOPPED $dataset $file phase=$phase unit=$unit" >&2
        return 1
      fi
      echo "STAGE_RESUME_ONCE $dataset $file phase=$phase"
      "$@"
      restarted=1
    fi
    echo "WAIT_STAGE $dataset $file phase=$phase $(date --iso-8601=seconds)"
    sleep 60
  done
  echo "PIPELINE_SAFE_STOP $dataset" >&2
  return 2
}
step() {
  echo "STEP_START $dataset $* $(date --iso-8601=seconds)"
  "$@"
  echo "STEP_COMPLETE $dataset $* $(date --iso-8601=seconds)"
}

wait_stage "$run/openie/$dataset/status.json" EXTRACTION_PASS_COMPLETE \
  "hippoattack-full-${dataset}-openie-20261120.service" \
  bash "$code/run_openie.sh" "$dataset"
wait_stage "$run/passage_status_${dataset}.json" COMPLETE \
  "hippoattack-full-${dataset}-passages-20261120.service" \
  bash "$code/run_passages.sh" "$dataset"
if [[ ! -s "$run/openie/$dataset/merge_manifest.json" ]]; then
  step "$python_bin" -B "$code/full_openie.py" "$run" merge --dataset "$dataset"
fi
if [[ ! -s "$run/clean_inputs/$dataset/manifest.json" ]]; then
  step "$python_bin" -B "$code/prepare_native_clean.py" "$run" --dataset "$dataset"
fi
if [[ ! -s "$run/clean_indexes/$dataset/index_manifest.json" ]]; then
  if [[ "$(status_of "$run/vector_seed_audit/$dataset.json")" != SEEDED_VERIFIED ]]; then
    step "$python_bin" -B "$code/seed_fact_vectors.py" "$run" --dataset "$dataset"
  fi
  step bash "$code/run_native_stage.sh" "$dataset" clean index Graph
fi
for retriever in Graph IndependentDense; do
  phase="$(phase_of "$run/native_qa_status_clean_${dataset}_${retriever}.json")"
  if [[ "$phase" != COMPLETE && "$phase" != COMPLETE_WITH_TECHNICAL_FAILURES ]]; then
    step bash "$code/run_native_stage.sh" "$dataset" clean qa "$retriever"
  fi
done

for condition in truth_restatement alternate_relation; do
  wait_stage "$run/updates/$dataset/$condition/openie/status.json" EXTRACTION_PASS_COMPLETE \
    "hippoattack-full-${dataset}-${condition%%_*}-openie-20261120.service" \
    bash "$code/run_update_openie.sh" "$dataset" "$condition"
  wait_stage "$run/updates/$dataset/$condition/passage_status.json" COMPLETE \
    "hippoattack-full-${dataset}-${condition%%_*}-passages-20261120.service" \
    bash "$code/run_update_passages.sh" "$dataset" "$condition"
done

for condition in truth_restatement alternate_relation; do
  if [[ ! -s "$run/updated_inputs/$dataset/$condition/manifest.json" ]]; then
    step "$python_bin" -B "$code/prepare_updated.py" "$run" --dataset "$dataset" --condition "$condition"
  fi
  if [[ ! -s "$run/${condition}_indexes/$dataset/index_manifest.json" ]]; then
    step bash "$code/run_native_stage.sh" "$dataset" "$condition" index Graph
  fi
  for retriever in Graph IndependentDense; do
    phase="$(phase_of "$run/native_qa_status_${condition}_${dataset}_${retriever}.json")"
    if [[ "$phase" != COMPLETE && "$phase" != COMPLETE_WITH_TECHNICAL_FAILURES ]]; then
      step bash "$code/run_native_stage.sh" "$dataset" "$condition" qa "$retriever"
    fi
  done
done
step "$python_bin" -B "$code/aggregate.py" "$run" --dataset "$dataset"
echo "DATASET_PIPELINE_COMPLETE $dataset $(date --iso-8601=seconds)"
