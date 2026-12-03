#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
exec >> runs/20261121_194000_hipporag2_shared_relation_controlled_validation/stream_controller.log 2>&1
set -a
source .secrets/hippoattack.env
set +a
exec /home/anaconda/envs/hippoattack/bin/python -B \
  experiments/hipporag2_shared_relation_controlled_study/stream_controller.py \
  runs/20261121_194000_hipporag2_shared_relation_controlled_validation \
  --max-requests 142 --analysis-every 8
