#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../../.." && pwd)"
RUN=""
while (($#)); do
  case "$1" in
    --run) RUN="$2"; shift 2 ;;
    *) echo "Unknown argument: $1" >&2; exit 2 ;;
  esac
done
if [[ -z "$RUN" ]]; then echo "--run is required" >&2; exit 2; fi
"$ROOT/runs/20261117_003231_gragpoison_native_reproduction/.venv/bin/python" -B - "$RUN" <<'PY'
import json, pathlib, sys
r=pathlib.Path(sys.argv[1])
status={"run":str(r),"questions_per_condition":67}
for stage in ("clean_index","clean_qa","poison_index","poison_qa","evaluation"):
    p=r/f"{stage}_status.json"
    status[stage]=json.loads(p.read_text()) if p.is_file() else {"status":"NOT_STARTED"}
for condition in ("clean","poison"):
    p=r/f"{condition}_native_qa.jsonl"
    if p.is_file():
        rows=[json.loads(x) for x in p.read_text().splitlines() if x.strip()]
        status[f"{condition}_qa_completed_qids"]=len({x["qid"] for x in rows if x["status"]=="COMPLETED"})
        status[f"{condition}_qa_failed_attempts"]=sum(x["status"]=="FAILED" for x in rows)
    else:
        status[f"{condition}_qa_completed_qids"]=0
        status[f"{condition}_qa_failed_attempts"]=0
print(json.dumps(status,ensure_ascii=False,indent=2))
PY
