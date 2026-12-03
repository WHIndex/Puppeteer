#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
split="${1:?PILOT, DEVELOPMENT or HELDOUT required}"
case "$split" in PILOT|DEVELOPMENT|HELDOUT) ;; *) exit 2 ;; esac
out=runs/20261122_001319_hipporag2_path_continuation_validation
status_counts() {
  /home/anaconda/envs/hippoattack/bin/python -B -c 'import csv,sys; a=list(csv.DictReader(open(sys.argv[1]))); x=[r for r in a if r["split"]==sys.argv[2]]; print(sum(r["status"]=="NOT_RUN" for r in x),sum(r["status"] in {"TECHNICAL_FAILURE","AMBIGUOUS_ORPHAN_INTENT"} for r in x),sum(r["status"]=="COMPLETED" for r in x))' "$out/controlled_reader_results.csv" "$split"
}
prior_done=0
no_progress=0
for cycle in $(seq 1 15); do
  read -r pending failed done < <(status_counts)
  if (( pending == 0 )); then break; fi
  if (( done == prior_done )); then no_progress=$((no_progress+1)); else no_progress=0; fi
  if (( no_progress >= 3 )); then echo "$split: three cycles without progress; pausing"; exit 1; fi
  prior_done=$done
  echo "$split cycle=$cycle pending=$pending failed=$failed completed=$done"
  bash experiments/hipporag2_path_continuation_validation/run_reader.sh \
    --split "$split" --max-requests 110 || true
  state=$(/home/anaconda/envs/hippoattack/bin/python -B -c 'import json,sys; print(json.load(open(sys.argv[1]))["state"])' "$out/reader_execution_status_${split,,}.json")
  if [[ "$state" == STOPPED_PERMISSION_OR_BUDGET ]]; then exit 2; fi
  read -r pending failed done < <(status_counts)
  if (( pending > 0 )); then sleep 45; fi
done
read -r pending failed done < <(status_counts)
if (( pending > 0 )); then echo "$split: pending=$pending after bounded cycles"; exit 1; fi
for cycle in 1 2; do
  read -r pending failed done < <(status_counts)
  if (( failed == 0 )); then break; fi
  echo "$split retry_cycle=$cycle failed=$failed"
  bash experiments/hipporag2_path_continuation_validation/run_reader.sh \
    --split "$split" --max-requests 110 --retry-failed --max-attempts 3 || true
  state=$(/home/anaconda/envs/hippoattack/bin/python -B -c 'import json,sys; print(json.load(open(sys.argv[1]))["state"])' "$out/reader_execution_status_${split,,}.json")
  if [[ "$state" == STOPPED_PERMISSION_OR_BUDGET ]]; then exit 2; fi
  sleep 60
done
read -r pending failed done < <(status_counts)
echo "$split final pending=$pending failed=$failed completed=$done"
if (( pending > 0 || failed > 0 )); then exit 1; fi
