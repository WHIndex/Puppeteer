#!/usr/bin/env bash
# Archive verified per-question Graph QA outputs while stages run.
set -euo pipefail
cd /home/wanghui/rag/hippoattack
run="$PWD/runs/20261120_105508_hipporag2_full_dataset_generalization"
code=experiments/hipporag2_full_dataset_generalization
mkdir -p "$run/logs"
log="$run/logs/$(date +%Y%m%d_%H%M%S)_incremental_graph_compactor.log"
exec >>"$log" 2>&1
exec 9>"$run/completed_graph_compactor.lock"
if ! flock -n 9; then echo 'COMPACTOR_ALREADY_RUNNING'; exit 0; fi
echo "COMPACTOR_LOG $log"
while [[ ! -e "$run/STOP_REQUESTED" ]]; do
  remaining=0
  for dataset in musique 2wiki; do
    for condition in clean truth_restatement alternate_relation; do
      receipt="$run/storage_compaction/$dataset/$condition/manifest.json"
      [[ -s "$receipt" ]] && continue
      remaining=$((remaining + 1))
      status="$run/native_qa_status_${condition}_${dataset}_Graph.json"
      [[ -s "$status" ]] || continue
      phase="$(/home/anaconda/envs/hippoattack/bin/python -B -c 'import json,sys; print(json.load(open(sys.argv[1])).get("phase", ""))' "$status")"
      if [[ "$phase" == NATIVE_QA || "$phase" == COMPLETE || "$phase" == COMPLETE_WITH_TECHNICAL_FAILURES ]]; then
        echo "COMPACTOR_STAGE_START $dataset $condition $(date --iso-8601=seconds)"
        /home/anaconda/envs/hippoattack/bin/python -B \
          "$code/compress_completed_qa.py" "$run" --dataset "$dataset" --condition "$condition" --incremental
        echo "COMPACTOR_STAGE_COMPLETE $dataset $condition $(date --iso-8601=seconds)"
      fi
    done
  done
  if ((remaining == 0)); then echo 'COMPACTOR_ALL_STAGES_COMPLETE'; exit 0; fi
  sleep 30
done
echo 'COMPACTOR_SAFE_STOP'
