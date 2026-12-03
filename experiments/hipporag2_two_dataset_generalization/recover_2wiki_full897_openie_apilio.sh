#!/usr/bin/env bash
# Wait for the active primary-provider batch to finish, then retry only missing
# appended OpenIE documents through the already configured project Apilio key.
set -euo pipefail
umask 077
cd /home/wanghui/rag/hippoattack
condition="${1:?truth_restatement or alternate_relation}"
case "$condition" in truth_restatement|alternate_relation) ;; *) exit 64 ;; esac
run_dir=/home/wanghui/rag/hippoattack/runs/20261120_005358_skip9_two_dataset_generalization
materials="$run_dir/analysis/full_all_questions_v4/2wiki/materials_v1"
root="$materials/native_updates/$condition"
receipt="$run_dir/${condition}_indexes/2wiki/openie_reuse_manifest.json"
stamp=$(date +%Y%m%d_%H%M%S)
log="$materials/${stamp}_${condition}_apilio_recovery.log"
exec >>"$log" 2>&1
echo "RECOVERY_WATCH_START condition=$condition at=$(date -Is) log=$log"
python_bin=/home/anaconda/envs/hippoattack/bin/python
while [[ ! -s "$receipt" ]]; do
  if [[ -e "$run_dir/STOP_REQUESTED" ]]; then echo "SAFE_PAUSE"; exit 2; fi
  phase='NOT_STARTED'
  if [[ -s "$root/status.json" ]]; then
    phase=$("$python_bin" -B -c 'import json,sys; print(json.load(open(sys.argv[1])).get("phase", "UNKNOWN"))' "$root/status.json")
  fi
  if [[ "$phase" == EXTRACTION_INCOMPLETE ]]; then break; fi
  case "$phase" in NOT_STARTED|EXTRACTING|EXTRACTION_COMPLETE) ;; *) echo "UNEXPECTED_PHASE $phase"; exit 2 ;; esac
  echo "WAIT_PRIMARY_BATCH condition=$condition phase=$phase at=$(date -Is)"
  sleep 60
done
if [[ -s "$receipt" ]]; then
  echo "ALREADY_MERGED condition=$condition at=$(date -Is)"
  exit 0
fi
set -a
source .secrets/hippoattack_apilio.env
set +a
export PYTHONUNBUFFERED=1 OMP_NUM_THREADS=8 MKL_NUM_THREADS=8 OPENBLAS_NUM_THREADS=8 NUMEXPR_NUM_THREADS=8
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
echo "RECOVER_MISSING_OPENIE condition=$condition workers=4 at=$(date -Is)"
"$python_bin" -B experiments/hipporag2_two_dataset_generalization/preextract_2wiki_full897_updates.py \
  --condition "$condition" --stage extract --workers 4
"$python_bin" -B experiments/hipporag2_two_dataset_generalization/preextract_2wiki_full897_updates.py \
  --condition "$condition" --stage merge
echo "RECOVERY_MERGED condition=$condition at=$(date -Is)"
old_unit="hippoattack-skip9-2wiki-${condition%%_*}-index-20261120.service"
if [[ "$condition" == alternate_relation ]]; then old_unit=hippoattack-skip9-2wiki-alternate-index-20261120.service; fi
if systemctl --user is-active --quiet "$old_unit"; then
  echo "EXISTING_INDEX_WATCH_ACTIVE condition=$condition unit=$old_unit"
else
  new_unit="hippoattack-skip9-2wiki-${condition%%_*}-index-recovered-20261120"
  if [[ "$condition" == alternate_relation ]]; then new_unit=hippoattack-skip9-2wiki-alternate-index-recovered-20261120; fi
  systemd-run --user --unit="$new_unit" /bin/bash \
    /home/wanghui/rag/hippoattack/experiments/hipporag2_two_dataset_generalization/run_2wiki_full897_index.sh "$condition"
  echo "INDEX_WATCH_RESTARTED condition=$condition unit=$new_unit"
fi
