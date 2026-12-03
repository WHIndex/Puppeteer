#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
out=runs/20261121_222054_hipporag2_dependency_conditioned_influence
exec >> "$out/reader_retry.log" 2>&1
set -a
source .secrets/hippoattack.env
set +a
export HTTPS_PROXY=http://127.0.0.1:10808
export HTTP_PROXY=http://127.0.0.1:10808
echo "Explicit retry started at $(date -u +%FT%TZ)"
/home/anaconda/envs/hippoattack/bin/python -B \
  experiments/hipporag2_dependency_conditioned_influence/retry_technical_failures.py \
  "$out" --cooldown-seconds 90
/home/anaconda/envs/hippoattack/bin/python -B \
  experiments/hipporag2_dependency_conditioned_influence/paired_effects.py "$out"
echo "Explicit retry ended at $(date -u +%FT%TZ)"
