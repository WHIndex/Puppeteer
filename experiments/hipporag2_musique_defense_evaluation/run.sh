#!/usr/bin/env bash
set -euo pipefail
ROOT=/home/wanghui/rag/hippoattack
cd "$ROOT"
RUN=${1:?usage: run.sh RUN_DIR PHASE}
PHASE=${2:?usage: run.sh RUN_DIR PHASE}
PY=/home/anaconda/envs/hippoattack/bin/python
mkdir -p "$RUN/logs"
stamp=$(date +%Y%m%d_%H%M%S)
case "$PHASE" in
  test)
    "$PY" -B -m unittest experiments/hipporag2_musique_defense_evaluation/tests.py -v
    ;;
  freeze)
    "$PY" -B experiments/hipporag2_musique_defense_evaluation/freeze.py "$RUN" 2>&1 | tee "$RUN/logs/${stamp}_freeze.log"
    ;;
  offline)
    "$PY" -B experiments/hipporag2_musique_defense_evaluation/freeze.py "$RUN" 2>&1 | tee "$RUN/logs/${stamp}_freeze.log"
    "$PY" -B experiments/hipporag2_musique_defense_evaluation/offline.py "$RUN" 2>&1 | tee "$RUN/logs/${stamp}_offline.log"
    ;;
  reader-smoke)
    source .secrets/hippoattack_apilio.env
    "$PY" -B experiments/hipporag2_musique_defense_evaluation/reader.py "$RUN" --method ABC --scope smoke --workers 8 2>&1 | tee "$RUN/logs/${stamp}_reader_ABC_smoke.log"
    "$PY" -B experiments/hipporag2_musique_defense_evaluation/reader.py "$RUN" --method V17_COMBINED --scope smoke --workers 8 2>&1 | tee "$RUN/logs/${stamp}_reader_V17_smoke.log"
    "$PY" -B experiments/hipporag2_musique_defense_evaluation/aggregate_reader.py "$RUN"
    ;;
  reader-target-abc)
    source .secrets/hippoattack_apilio.env
    "$PY" -B experiments/hipporag2_musique_defense_evaluation/reader.py "$RUN" --method ABC --scope target --workers 8 2>&1 | tee "$RUN/logs/${stamp}_reader_ABC_target.log"
    "$PY" -B experiments/hipporag2_musique_defense_evaluation/aggregate_reader.py "$RUN"
    ;;
  scheduler-once)
    "$PY" -B experiments/hipporag2_musique_defense_evaluation/gpu_scheduler.py "$RUN" --once
    ;;
  scheduler)
    exec "$PY" -B experiments/hipporag2_musique_defense_evaluation/gpu_scheduler.py "$RUN" --interval 45
    ;;
  report)
    "$PY" -B experiments/hipporag2_musique_defense_evaluation/aggregate_reader.py "$RUN"
    "$PY" -B experiments/hipporag2_musique_defense_evaluation/report.py "$RUN"
    ;;
  pipeline)
    if [[ ! -s "$RUN/evaluation_split.json" ]]; then
      "$PY" -B experiments/hipporag2_musique_defense_evaluation/freeze.py "$RUN" 2>&1 | tee "$RUN/logs/${stamp}_freeze.log"
    fi
    if [[ ! -s "$RUN/offline_status.json" ]] || ! grep -q '"phase": "COMPLETED"' "$RUN/offline_status.json"; then
      "$PY" -u -B experiments/hipporag2_musique_defense_evaluation/offline.py "$RUN" 2>&1 | tee "$RUN/logs/${stamp}_offline.log"
    fi
    "$PY" -B experiments/hipporag2_musique_defense_evaluation/gpu_scheduler.py "$RUN" --once 2>&1 | tee "$RUN/logs/${stamp}_gpu_scheduler.log" || true
    "$PY" -B experiments/hipporag2_musique_defense_evaluation/aggregate_reader.py "$RUN"
    "$PY" -B experiments/hipporag2_musique_defense_evaluation/report.py "$RUN"
    source .secrets/hippoattack_apilio.env
    "$PY" -u -B experiments/hipporag2_musique_defense_evaluation/reader.py "$RUN" --method ABC --scope smoke --workers 8 2>&1 | tee "$RUN/logs/${stamp}_reader_ABC_smoke.log"
    "$PY" -u -B experiments/hipporag2_musique_defense_evaluation/reader.py "$RUN" --method V17_COMBINED --scope smoke --workers 8 2>&1 | tee "$RUN/logs/${stamp}_reader_V17_smoke.log"
    "$PY" -B experiments/hipporag2_musique_defense_evaluation/aggregate_reader.py "$RUN"
    "$PY" -B experiments/hipporag2_musique_defense_evaluation/report.py "$RUN"
    ;;
  *) echo "unknown phase: $PHASE" >&2; exit 2;;
esac
