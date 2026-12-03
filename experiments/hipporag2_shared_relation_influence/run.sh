#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/../.."
OUT="${1:-runs/20261121_161900_hipporag2_shared_relation_influence}"
PY="${PYTHON:-python}"
mkdir -p "$OUT"

stage() {
  local artifact="$1"
  shift
  if [[ "${FORCE:-0}" == "1" || ! -s "$OUT/$artifact" ]]; then
    "$@"
  else
    echo "skip $artifact"
  fi
}

if [[ "${FORCE:-0}" == "1" && -s "$OUT/cross_query_reader_results.csv" ]] &&
   rg -q ',COMPLETED,' "$OUT/cross_query_reader_results.csv"; then
  echo "Refusing FORCE rebuild: completed Reader rows exist. Use the resumable conditions_run.py instead." >&2
  exit 2
fi

stage selected_relation_groups.csv "$PY" -B experiments/hipporag2_shared_relation_influence/audit_select.py "$OUT"
stage verified_shared_relation_groups.csv "$PY" -B experiments/hipporag2_shared_relation_influence/audit_review.py "$OUT"
if [[ ! -s "$OUT/api_preflight.json" ]]; then
  "$PY" -B -c 'import json,sys;open(sys.argv[1],"w").write(json.dumps({"status":"NOT_CHECKED","reason":"Offline replay; run explicit preflight before Reader evaluation"},indent=2)+"\n")' "$OUT/api_preflight.json"
fi
stage cross_query_reader_results.csv "$PY" -B experiments/hipporag2_shared_relation_influence/conditions_prepare.py "$OUT"
if [[ "${RUN_READER:-0}" == "1" ]]; then
  "$PY" -B experiments/hipporag2_shared_relation_influence/conditions_run.py "$OUT" --max-requests "${MAX_READER_REQUESTS:-12}"
fi
"$PY" -B experiments/hipporag2_shared_relation_influence/model_influence.py "$OUT"
"$PY" -B experiments/hipporag2_shared_relation_influence/analyze_groups.py "$OUT"
"$PY" -B experiments/hipporag2_shared_relation_influence/finalize.py "$OUT"
