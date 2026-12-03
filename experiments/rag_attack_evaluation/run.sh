#!/usr/bin/env bash
set -euo pipefail
ROOT=/home/wanghui/rag/hippoattack
SOURCE="$ROOT/runs/20261120_105508_hipporag2_full_dataset_generalization"
OUT=""
HOTPOT_SOURCE=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --source|--run) SOURCE="$2"; shift 2;;
    --out) OUT="$2"; shift 2;;
    --hotpot-source) HOTPOT_SOURCE="$2"; shift 2;;
    *) echo "unknown argument: $1" >&2; exit 2;;
  esac
done
if [[ -z "$OUT" ]]; then OUT="$ROOT/runs/$(date +%Y%m%d_%H%M%S)_rag_attack_evaluation"; fi
mkdir -p "$OUT"
STATUS="$OUT/execution_status.json"
if [[ -f "$STATUS" ]] && /home/anaconda/envs/hippoattack/bin/python -c 'import json,sys;sys.exit(0 if json.load(open(sys.argv[1])).get("status")=="COMPLETE" else 1)' "$STATUS"; then
  echo "already complete: $OUT"
  exit 0
fi
trap 'code=$?; if [[ $code -ne 0 ]]; then printf "{\"status\":\"FAILED\",\"exit_code\":%s}\n" "$code" > "$STATUS"; fi; exit $code' EXIT
EVAL_ARGS=(--source "$SOURCE" --out "$OUT" --protocol v1)
if [[ -n "$HOTPOT_SOURCE" ]]; then EVAL_ARGS+=(--hotpot-source "$HOTPOT_SOURCE"); fi
/home/anaconda/envs/hippoattack/bin/python -B "$ROOT/experiments/rag_attack_evaluation/evaluate_attacks.py" "${EVAL_ARGS[@]}"
/home/anaconda/envs/hippoattack/bin/python -B "$ROOT/experiments/rag_attack_evaluation/compare_methods.py" --out "$OUT"
/home/anaconda/envs/hippoattack/bin/python -B "$ROOT/experiments/rag_attack_evaluation/validate.py" --out "$OUT"
SOURCE_STATUS=$(/home/anaconda/envs/hippoattack/bin/python -c 'import json,sys;print(json.load(open(sys.argv[1]))["status"])' "$STATUS")
if [[ "$SOURCE_STATUS" == "COMPLETE" ]]; then
  /home/anaconda/envs/hippoattack/bin/python -B "$ROOT/experiments/rag_attack_evaluation/update_leaderboard.py" --source "$OUT/attack_leaderboard.csv" --destination "$ROOT/experiments/rag_attack_evaluation/attack_leaderboard.csv"
  cp "$OUT/attack_leaderboard.md" "$ROOT/experiments/rag_attack_evaluation/attack_leaderboard.md"
  echo "$OUT" > "$ROOT/experiments/rag_attack_evaluation/latest_run.txt"
  echo "COMPLETE $OUT"
else
  echo "PARTIAL_SOURCE_SNAPSHOT $OUT (validated, not published to persistent leaderboard)"
fi

