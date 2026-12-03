#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
out=runs/20261121_222054_hipporag2_dependency_conditioned_influence
exec >> "$out/reader_resume.log" 2>&1
echo "Reader resume started at $(date -u +%FT%TZ)"
export HTTPS_PROXY=http://127.0.0.1:10808
export HTTP_PROXY=http://127.0.0.1:10808
bash experiments/hipporag2_dependency_conditioned_influence/reader_entry.sh 46 \
  --resume-after-failure --failure-threshold 3 --batch-size 6
/home/anaconda/envs/hippoattack/bin/python -B \
  experiments/hipporag2_dependency_conditioned_influence/paired_effects.py "$out"
echo "Reader resume ended at $(date -u +%FT%TZ)"
