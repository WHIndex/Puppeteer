#!/usr/bin/env bash
set -euo pipefail
ROOT=/home/wanghui/rag/hippoattack
PY=/home/anaconda/envs/hippoattack/bin/python
SOURCE="$ROOT/runs/20261120_105508_hipporag2_full_dataset_generalization"
HOTPOT="$ROOT/runs/20261122_141127_hipporag2_hotpot_full_generalization"
LEGACY="$ROOT/runs/20261122_135203_rag_attack_evaluation"
OUT=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --source) SOURCE="$(realpath -m "$2")";shift 2;;
    --hotpot-source) HOTPOT="$(realpath -m "$2")";shift 2;;
    --legacy-v1) LEGACY="$(realpath -m "$2")";shift 2;;
    --out) OUT="$(realpath -m "$2")";shift 2;;
    *) echo "unknown argument: $1" >&2;exit 2;;
  esac
done
if [[ -z "$OUT" ]]; then OUT="$ROOT/runs/$(date +%Y%m%d_%H%M%S)_rag_attack_eval_v1_1";fi
mkdir -p "$OUT" "$OUT/logs" "$OUT/pids" "$OUT/locks"
exec {eval_lock}>"$OUT/locks/evaluation.lock"
if ! flock -n "$eval_lock";then echo "evaluation already active: $OUT" >&2;exit 3;fi
if [[ -s "$OUT/execution_status.json" ]] && "$PY" -c 'import json,sys;sys.exit(0 if json.load(open(sys.argv[1])).get("status")=="COMPLETE" else 1)' "$OUT/execution_status.json";then
  echo "already complete: $OUT";exit 0
fi
"$PY" -c 'import json,os,sys,datetime,pathlib;p=pathlib.Path(sys.argv[1]);v={"status":"RUNNING","protocol":"rag-attack-eval-v1.1","started_at":datetime.datetime.now(datetime.timezone.utc).isoformat(),"reader_api_calls":0,"generated_attack_materials":0};q=p.with_suffix(p.suffix+".pending");q.write_text(json.dumps(v,indent=2)+"\n");os.replace(q,p)' "$OUT/execution_status.json"

"$PY" -B "$ROOT/experiments/rag_attack_evaluation/monitor_hotpotqa.py" --run "$HOTPOT" --out "$OUT/hotpotqa_monitor.json"
V1="$OUT/v1_snapshot"
mkdir -p "$V1"
"$PY" -B "$ROOT/experiments/rag_attack_evaluation/evaluate_attacks.py" --source "$SOURCE" --hotpot-source "$HOTPOT" --out "$V1" --protocol v1
"$PY" -B "$ROOT/experiments/rag_attack_evaluation/compare_methods.py" --out "$V1"
"$PY" -B "$ROOT/experiments/rag_attack_evaluation/validate.py" --out "$V1"
"$PY" -B "$ROOT/experiments/rag_attack_evaluation/evaluate_v1_1.py" --v1-snapshot "$V1" --legacy-v1 "$LEGACY" --monitor "$OUT/hotpotqa_monitor.json" --out "$OUT"
"$PY" -B "$ROOT/experiments/rag_attack_evaluation/validate_v1_1.py" --out "$OUT" --legacy-v1 "$LEGACY"
echo "COMPLETE $OUT"
