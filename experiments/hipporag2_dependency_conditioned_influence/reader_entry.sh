#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
set -a
source .secrets/hippoattack.env
set +a
exec /home/anaconda/envs/hippoattack/bin/python -B \
  experiments/hipporag2_dependency_conditioned_influence/reader_gpt4o.py \
  runs/20261121_222054_hipporag2_dependency_conditioned_influence \
  --max-requests "${1:-1}" "${@:2}"
