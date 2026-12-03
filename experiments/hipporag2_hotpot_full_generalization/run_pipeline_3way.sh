#!/usr/bin/env bash
# Resume-safe sequence. Each stage skips completed QID checkpoints.
set -euo pipefail
ROOT=/home/wanghui/rag/hippoattack
RUN="${1:?run directory required}"
LAUNCHER="$ROOT/experiments/hipporag2_hotpot_full_generalization/run_gpu_stage_3way.sh"

# The project credential file intentionally uses shell `export` syntax, which
# systemd EnvironmentFile does not parse. Source it inside the trusted entry
# point without ever echoing values into logs.
set -a
source "$ROOT/.secrets/hippoattack.env"
set +a

stages=(
  queries
  qa_clean_graph qa_clean_dense
  qa_normal_graph qa_normal_dense
  qa_attack_graph qa_attack_dense
)
for stage in "${stages[@]}"; do
  status="$RUN/stage_status_${stage}.json"
  if [[ -s "$status" ]] && grep -q '"phase": "COMPLETE"' "$status"; then
    echo "SKIP_COMPLETE $stage"
    continue
  fi
  echo "START $stage $(date --iso-8601=seconds)"
  bash "$LAUNCHER" "$RUN" "$stage"
  echo "DONE $stage $(date --iso-8601=seconds)"
done

# A stage pass may contain transient gateway failures.  Re-run only incomplete
# QIDs: successful .json.zst checkpoints and exact-response cache entries are
# always skipped.  Stop after a no-progress round so systemd can restart with
# backoff instead of hot-looping during a provider outage.
for recovery_round in 1 2 3 4; do
  progress=0
  for stage in "${stages[@]:1}"; do
    case "$stage" in
      qa_clean_*) base=native_clean_results; condition=clean ;;
      qa_normal_*) base=native_update_results; condition=truth_restatement ;;
      qa_attack_*) base=native_update_results; condition=alternate_relation ;;
    esac
    case "$stage" in *_graph) retriever=Graph ;; *_dense) retriever=IndependentDense ;; esac
    result_dir="$RUN/$base/$condition/hotpotqa/$retriever"
    before=$(find "$result_dir" -name '*.json.zst' 2>/dev/null | wc -l)
    if (( before >= 1000 )); then
      continue
    fi
    echo "RECOVERY_START round=$recovery_round stage=$stage complete=$before"
    bash "$LAUNCHER" "$RUN" "$stage"
    after=$(find "$result_dir" -name '*.json.zst' 2>/dev/null | wc -l)
    if (( after > before )); then progress=1; fi
    echo "RECOVERY_DONE round=$recovery_round stage=$stage complete=$after"
  done
  if (( progress == 0 )); then
    echo "RECOVERY_PAUSE_NO_PROGRESS round=$recovery_round"
    exit 75
  fi
done

missing=0
for stage in "${stages[@]:1}"; do
  case "$stage" in
    qa_clean_*) base=native_clean_results; condition=clean ;;
    qa_normal_*) base=native_update_results; condition=truth_restatement ;;
    qa_attack_*) base=native_update_results; condition=alternate_relation ;;
  esac
  case "$stage" in *_graph) retriever=Graph ;; *_dense) retriever=IndependentDense ;; esac
  result_dir="$RUN/$base/$condition/hotpotqa/$retriever"
  count=$(find "$result_dir" -name '*.json.zst' 2>/dev/null | wc -l)
  if (( count != 1000 )); then
    echo "INCOMPLETE stage=$stage complete=$count expected=1000"
    missing=1
  fi
done
if (( missing )); then exit 75; fi
echo "PIPELINE_COMPLETE all_six_scopes=1000"

# Final offline aggregation and the same unified evaluator used by 2Wiki and
# MuSiQue. This runs only after all six Hotpot scopes have 1000 checkpoints.
"/home/anaconda/envs/hippoattack/bin/python" -B \
  "$ROOT/experiments/hipporag2_hotpot_full_generalization/aggregate.py" "$RUN"
"/home/anaconda/envs/hippoattack/bin/python" -B \
  "$ROOT/experiments/hipporag2_hotpot_full_generalization/report_from_results.py" "$RUN"
bash "$ROOT/experiments/rag_attack_evaluation/run.sh" \
  --source "$ROOT/runs/20261120_105508_hipporag2_full_dataset_generalization" \
  --hotpot-source "$RUN" --out "$RUN/three_dataset_evaluation_final"
echo "FINAL_REPORT_READY $RUN/three_dataset_evaluation_final/report_zh.md"
