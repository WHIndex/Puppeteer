#!/usr/bin/env bash
# Wait for both original OpenIE batches; freeze the common-success materials.
set -euo pipefail
umask 077
cd /home/wanghui/rag/hippoattack
run_dir=/home/wanghui/rag/hippoattack/runs/20261120_005358_skip9_two_dataset_generalization
materials="$run_dir/analysis/full_all_questions_v4/2wiki/materials_v1"
stamp=$(date +%Y%m%d_%H%M%S)
log="$run_dir/${stamp}_2wiki_paired_skip_wait.log"
exec >>"$log" 2>&1
echo "PAIRED_SKIP_WAIT_START at=$(date -Is) log=$log"
python_bin=/home/anaconda/envs/hippoattack/bin/python
while true; do
  [[ ! -e "$run_dir/STOP_REQUESTED" ]] || { echo SAFE_PAUSE; exit 2; }
  ready=1
  for condition in truth_restatement alternate_relation; do
    status="$materials/native_updates/$condition/status.json"
    if [[ ! -s "$status" ]]; then ready=0; continue; fi
    phase=$("$python_bin" -B -c 'import json,sys;print(json.load(open(sys.argv[1])).get("phase"))' "$status")
    case "$phase" in EXTRACTION_COMPLETE|EXTRACTION_INCOMPLETE) ;; *) ready=0 ;; esac
  done
  if (( ready )); then break; fi
  echo "WAIT_FIRST_PASS_OPENIE at=$(date -Is)"
  sleep 60
done
"$python_bin" -B experiments/hipporag2_two_dataset_generalization/prepare_2wiki_paired_skip.py
echo "PAIRED_SKIP_FROZEN at=$(date -Is)"
for condition in truth_restatement alternate_relation; do
  short=truth
  if [[ "$condition" == alternate_relation ]]; then short=alternate; fi
  unit="hippoattack-skip9-2wiki-${short}-paired-skip-index-20261120"
  systemd-run --user --unit="$unit" /bin/bash \
    /home/wanghui/rag/hippoattack/experiments/hipporag2_two_dataset_generalization/run_2wiki_paired_skip_index.sh "$condition"
  echo "PAIRED_INDEX_SCHEDULED unit=$unit at=$(date -Is)"
done
