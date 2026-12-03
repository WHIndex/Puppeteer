#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
python_bin=/home/anaconda/envs/hippoattack/bin/python
audit_output=$("$python_bin" -B experiments/hipporag2_two_dataset_generalization/audit.py)
printf '%s\n' "$audit_output"
run_dir=${audit_output%%$'\n'*}
"$python_bin" -B experiments/hipporag2_two_dataset_generalization/plan_clean_baseline.py "$run_dir"
"$python_bin" -B experiments/hipporag2_two_dataset_generalization/materialize_clean_corpus.py "$run_dir"
"$python_bin" -B experiments/hipporag2_two_dataset_generalization/finalize_offline.py "$run_dir"
"$python_bin" -B experiments/hipporag2_two_dataset_generalization/verify.py "$run_dir"
"$python_bin" -B experiments/hipporag2_two_dataset_generalization/seal.py "$run_dir"
printf '%s\n' "$run_dir" > experiments/hipporag2_two_dataset_generalization/current_run.txt
printf 'Report: %s/report_zh.md\n' "$run_dir"
