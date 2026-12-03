#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
set -a
source .secrets/hippoattack.env
set +a
exec /home/anaconda/envs/hippoattack/bin/python -B \
  experiments/hipporag2_chain_influence_model/synthetic_reader.py \
  runs/20261121_215310_hipporag2_chain_influence_model \
  --max-requests "${1:-12}"
