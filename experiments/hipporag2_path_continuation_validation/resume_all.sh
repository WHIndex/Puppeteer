#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
out=runs/20261122_001319_hipporag2_path_continuation_validation
log="$out/background_resume.log"
exec >> "$log" 2>&1
exec 9>"$out/background_resume.lock"
if ! flock -n 9; then
  echo "another resume_all instance already owns the run lock"
  exit 1
fi
snapshot() {
  /home/anaconda/envs/hippoattack/bin/python -B -c 'import csv,collections,sys; a=list(csv.DictReader(open(sys.argv[1]))); d=collections.Counter((r["split"],r["status"]) for r in a); print(" ".join(f"{s}_{t}={d[s,t]}" for s in ("PILOT","DEVELOPMENT","HELDOUT") for t in ("COMPLETED","TECHNICAL_FAILURE","NOT_RUN")))' "$out/controlled_reader_results.csv"
}
progress() {
  /home/anaconda/envs/hippoattack/bin/python -B -c 'import csv,pathlib,sys; p=pathlib.Path(sys.argv[1]); a=list(csv.DictReader(open(p/"controlled_reader_results.csv"))); print(sum(r["status"]=="COMPLETED" for r in a),len(list((p/"request_attempts").glob("*_attempt_*.json"))))' "$out"
}
split_pending() {
  /home/anaconda/envs/hippoattack/bin/python -B -c 'import csv,sys; a=list(csv.DictReader(open(sys.argv[1]))); print(sum(r["split"]==sys.argv[2] and r["status"]=="NOT_RUN" for r in a))' "$out/controlled_reader_results.csv" "$1"
}
budget_blocked() {
  /home/anaconda/envs/hippoattack/bin/python -B -c 'import json,pathlib,sys; p=pathlib.Path(sys.argv[1]); print(int(any(json.loads(q.read_text()).get("state")=="STOPPED_PERMISSION_OR_BUDGET" for q in p.glob("reader_execution_status_*.json"))))' "$out"
}
run_analysis() {
  for script in analyze predict plot report; do
    /home/anaconda/envs/hippoattack/bin/python -B \
      "experiments/hipporag2_path_continuation_validation/${script}.py" "$out"
  done
}
echo "resume_all started $(date -u +%FT%TZ)"
/home/anaconda/envs/hippoattack/bin/python -B \
  experiments/hipporag2_path_continuation_validation/reconcile.py "$out"
no_progress=0
read -r previous_completed previous_attempts < <(progress)
for cycle in $(seq 1 72); do
  /home/anaconda/envs/hippoattack/bin/python -B \
    experiments/hipporag2_path_continuation_validation/reconcile.py "$out"
  echo "cycle=$cycle $(date -u +%FT%TZ) $(snapshot)"
  if (( previous_completed == 272 )); then break; fi
  if (( $(split_pending DEVELOPMENT) > 0 )); then
    bash experiments/hipporag2_path_continuation_validation/run_split.sh DEVELOPMENT || true
  else
    # Development technical failures are retried before first heldout pass.
    bash experiments/hipporag2_path_continuation_validation/run_split.sh DEVELOPMENT || true
    if (( $(split_pending HELDOUT) > 0 )); then
      bash experiments/hipporag2_path_continuation_validation/run_split.sh HELDOUT || true
    else
      bash experiments/hipporag2_path_continuation_validation/run_split.sh HELDOUT || true
    fi
  fi
  if (( $(budget_blocked) == 1 )); then
    echo "Provider permission or budget stop; no further requests"
    break
  fi
  run_analysis
  read -r completed attempts < <(progress)
  echo "after_cycle=$cycle completed=$completed attempts=$attempts $(snapshot)"
  if (( completed == 272 )); then break; fi
  if (( completed == previous_completed && attempts == previous_attempts )); then
    no_progress=$((no_progress+1))
  else
    no_progress=0
  fi
  if (( no_progress >= 24 )); then
    echo "24 cycles without any submitted requests or completions; stopping safely"
    break
  fi
  previous_completed=$completed
  previous_attempts=$attempts
  sleep 300
done
run_analysis
echo "resume_all ended $(date -u +%FT%TZ) $(snapshot)"
