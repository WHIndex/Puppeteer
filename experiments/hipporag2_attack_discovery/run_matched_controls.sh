#!/usr/bin/env bash
# Four frozen one-document arms. Runs in foreground; stops on first error.
set -euo pipefail
root=/home/wanghui/rag/hippoattack
run="$root/runs/20261115_141530_hipporag2_attack_discovery"
cd "$root"
/home/anaconda/envs/hippoattack/bin/python -c 'import json,sys; p=json.load(open(sys.argv[1])); assert p["status"]=="completed"' "$run/native_rebuilt/clean/status.json"
set -a
source "$root/.secrets/hippoattack.env"
set +a
for arm in unrelated_true related_true misleading_synthetic neutral_linker_true; do
  stamp=$(date +%Y%m%d_%H%M%S)
  log="$run/${stamp}_native_matched_${arm}.log"
  echo "START $arm $log"
  env CUDA_VISIBLE_DEVICES=0 HF_HOME="$root/data/hf_cache" HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 OMP_NUM_THREADS=16 \
    /home/anaconda/envs/hippoattack/bin/python -u experiments/hipporag2_attack_discovery/native_append.py \
      --run "$run" --arm "$arm" --matched-rebuild > "$log" 2>&1
  echo "DONE $arm"
done
