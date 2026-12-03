#!/usr/bin/env bash
set -euo pipefail

study_out="${1:-runs/20261121_164500_hipporag2_shared_relation_controlled_study}"
study_python="${STUDY_PYTHON:-/home/anaconda/envs/hippoattack/bin/python}"
study_retrieval_python="${STUDY_RETRIEVAL_PYTHON:-python3}"
study_code="experiments/hipporag2_shared_relation_controlled_study"

mkdir -p "$study_out"
if [[ ! -f "$study_out/verified_relation_groups.csv" ]]; then
  "$study_python" -B "$study_code/materials.py" "$study_out"
fi
"$study_python" -B "$study_code/dependency.py" "$study_out"
"$study_retrieval_python" -B "$study_code/retrieval_compare.py" "$study_out"
"$study_python" -B "$study_code/reconcile.py" "$study_out"
if [[ "${RUN_READER:-0}" == "1" ]]; then
  "$study_python" -B "$study_code/reader_resume.py" "$study_out" --max-requests "${MAX_READER_REQUESTS:-12}"
  "$study_python" -B "$study_code/reconcile.py" "$study_out"
fi
"$study_python" -B "$study_code/outcomes.py" "$study_out"
"$study_python" -B "$study_code/summarize.py" "$study_out"
"$study_python" -B "$study_code/model_controlled.py" "$study_out"
"$study_python" -B "$study_code/finalize.py" "$study_out"
