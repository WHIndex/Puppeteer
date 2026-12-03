#!/usr/bin/env bash
set -u
cd /home/wanghui/rag/hippoattack

split="${1:?split required}"
max_cycles="${2:-30}"
out="runs/20261122_092005_hipporag2_influence_factor_confirmation"
log="$out/resume_${split,,}.log"
lock="$out/resume_${split,,}.lock"

exec 9>"$lock"
if ! flock -n 9; then
  printf '%s split=%s another resume process owns the lock\n' "$(date -Is)" "$split" | tee -a "$log"
  exit 2
fi

counts() {
  /home/anaconda/envs/hippoattack/bin/python - "$out" "$split" <<'PY'
import csv, sys
from collections import Counter
out, split = sys.argv[1:]
with open(out + '/confirmation_reader_results.csv', newline='') as f:
    rows=[r for r in csv.DictReader(f) if r['split']==split]
c=Counter(r['status'] for r in rows)
print(c.get('COMPLETED',0), c.get('TECHNICAL_FAILURE',0), c.get('NOT_RUN',0), c.get('AMBIGUOUS_ORPHAN_INTENT',0), len(rows))
PY
}

for ((cycle=1; cycle<=max_cycles; cycle++)); do
  read -r before_done before_failed before_new before_ambiguous total < <(counts)
  printf '%s cycle=%d split=%s before completed=%d failed=%d not_run=%d ambiguous=%d total=%d\n' \
    "$(date -Is)" "$cycle" "$split" "$before_done" "$before_failed" "$before_new" "$before_ambiguous" "$total" | tee -a "$log"
  if (( before_done == total )); then
    exit 0
  fi
  if (( before_done + before_ambiguous == total )); then
    printf '%s split=%s all non-ambiguous requests completed; %d orphan intent preserved\n' \
      "$(date -Is)" "$split" "$before_ambiguous" | tee -a "$log"
    exit 5
  fi

  if (( before_failed > 0 )); then
    bash experiments/hipporag2_influence_factor_confirmation/run_confirmation_reader.sh \
      --split "$split" --max-requests "$before_failed" --retry-failed --max-attempts 20 2>&1 | tee -a "$log"
  fi
  read -r mid_done mid_failed mid_new mid_ambiguous total < <(counts)
  if (( mid_new > 0 )); then
    bash experiments/hipporag2_influence_factor_confirmation/run_confirmation_reader.sh \
      --split "$split" --max-requests "$mid_new" --max-attempts 20 2>&1 | tee -a "$log"
  fi

  read -r after_done after_failed after_new after_ambiguous total < <(counts)
  printf '%s cycle=%d split=%s after completed=%d failed=%d not_run=%d ambiguous=%d total=%d\n' \
    "$(date -Is)" "$cycle" "$split" "$after_done" "$after_failed" "$after_new" "$after_ambiguous" "$total" | tee -a "$log"
  if (( after_done == total )); then
    exit 0
  fi
  if (( after_done + after_ambiguous == total )); then
    printf '%s split=%s all non-ambiguous requests completed; %d orphan intent preserved\n' \
      "$(date -Is)" "$split" "$after_ambiguous" | tee -a "$log"
    exit 5
  fi
  if (( after_done == before_done )); then
    sleep 45
  else
    sleep 12
  fi
done

printf '%s stopping after finite cycle budget; ledger remains resumable\n' "$(date -Is)" | tee -a "$log"
exit 4
