#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
set -a
source .secrets/hippoattack.env
set +a
export OPENAI_BASE_URL=https://api.key77qiqi.xyz/v1
export HTTPS_PROXY=http://127.0.0.1:10808
export HTTP_PROXY=http://127.0.0.1:10808
exec /home/anaconda/envs/hippoattack/bin/python -B \
  experiments/hipporag2_path_continuation_validation/reader.py \
  runs/20261122_001319_hipporag2_path_continuation_validation "$@"
