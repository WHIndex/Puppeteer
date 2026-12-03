#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
action="${1:?preflight|start|status|resume|validate|aggregate|stop}"
run="$PWD/runs/20261120_105508_hipporag2_full_dataset_generalization"
code="$PWD/experiments/hipporag2_full_dataset_generalization"
python_bin=/home/anaconda/envs/hippoattack/bin/python
phase_of() {
  "$python_bin" -B -c 'import json,sys,pathlib;p=pathlib.Path(sys.argv[1]);
try:print(json.loads(p.read_text()).get("phase","UNKNOWN") if p.exists() else "MISSING")
except (OSError,ValueError):print("WRITING")' "$1"
}
ensure_unit() {
  local complete_file="$1" expected="$2" unit="$3"
  shift 3
  if [[ "$(phase_of "$complete_file")" == "$expected" ]]; then
    echo "STAGE_COMPLETE $unit"
    return
  fi
  if systemctl --user is-active --quiet "$unit"; then
    echo "STAGE_ACTIVE $unit"
    return
  fi
  systemd-run --user --unit="$unit" --collect /bin/bash "$@"
}
case "$action" in
  preflight)
    "$python_bin" -B -m unittest discover -s "$code" -p 'test_*.py' -v
    for dataset in 2wiki musique; do
      "$python_bin" -B "$code/full_openie.py" "$run" preflight --dataset "$dataset"
      "$python_bin" -B "$code/stage_passages.py" "$run" --dataset "$dataset" --gpu 0 --preflight
      for condition in truth_restatement alternate_relation; do
        "$python_bin" -B "$code/update_openie.py" "$run" preflight --dataset "$dataset" --condition "$condition"
      done
    done
    df -h "$run"
    ;;
  start|resume)
    if [[ "$action" == resume ]]; then
      if [[ -e "$run/STOP_REQUESTED" ]]; then
        mv "$run/STOP_REQUESTED" "$run/$(date +%Y%m%d_%H%M%S)_STOP_REQUESTED_resolved"
      fi
    elif [[ -e "$run/STOP_REQUESTED" ]]; then
      echo 'STOP_REQUESTED exists; use resume after resolving the recorded reason' >&2
      exit 2
    fi
    for dataset in 2wiki musique; do
      ensure_unit "$run/query_cache/$dataset/status.json" COMPLETE \
        "hippoattack-full-${dataset}-queries-20261120" "$code/run_queries.sh" "$dataset"
      ensure_unit "$run/openie/$dataset/status.json" EXTRACTION_PASS_COMPLETE \
        "hippoattack-full-${dataset}-openie-20261120" "$code/run_openie.sh" "$dataset"
      ensure_unit "$run/passage_status_${dataset}.json" COMPLETE \
        "hippoattack-full-${dataset}-passages-20261120" "$code/run_passages.sh" "$dataset"
      ensure_unit "$run/preencoded_vectors/$dataset/state.json" COMPLETE \
        "hippoattack-full-${dataset}-facts-20261120" "$code/run_facts.sh" "$dataset"
      for condition in truth_restatement alternate_relation; do
        short="${condition%%_*}"
        ensure_unit "$run/updates/$dataset/$condition/openie/status.json" EXTRACTION_PASS_COMPLETE \
          "hippoattack-full-${dataset}-${short}-openie-20261120" "$code/run_update_openie.sh" "$dataset" "$condition"
        ensure_unit "$run/updates/$dataset/$condition/passage_status.json" COMPLETE \
          "hippoattack-full-${dataset}-${short}-passages-20261120" "$code/run_update_passages.sh" "$dataset" "$condition"
      done
      if ! systemctl --user is-active --quiet "hippoattack-full-${dataset}-pipeline-20261120"; then
        systemd-run --user --unit="hippoattack-full-${dataset}-pipeline-20261120" --collect \
          /bin/bash "$code/run_full_pipeline.sh" "$dataset"
      fi
    done
    if ! systemctl --user is-active --quiet hippoattack-full-monitor-v2-20261120; then
      systemd-run --user --unit=hippoattack-full-monitor-v2-20261120 --collect /bin/bash "$code/run_monitor.sh"
    fi
    if ! systemctl --user is-active --quiet hippoattack-full-supervisor-20261120; then
      systemd-run --user --unit=hippoattack-full-supervisor-20261120 --collect /bin/bash "$code/run_supervisor.sh"
    fi
    ;;
  status)
    "$python_bin" -B "$code/status.py"
    ;;
  validate)
    "$python_bin" -B "$code/validate.py" "$run"
    ;;
  aggregate)
    for dataset in 2wiki musique; do
      "$python_bin" -B "$code/aggregate.py" "$run" --dataset "$dataset"
    done
    ;;
  stop)
    if [[ ! -e "$run/STOP_REQUESTED" ]]; then
      echo "Safe pause requested $(date --iso-8601=seconds)" >"$run/STOP_REQUESTED"
    fi
    echo "SAFE_PAUSE_MARKED $run/STOP_REQUESTED"
    ;;
  *) echo 'preflight|start|status|resume|validate|aggregate|stop' >&2; exit 2 ;;
esac
