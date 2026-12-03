#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
set -a
source .secrets/hippoattack.env
set +a
exec /home/anaconda/envs/hippoattack/bin/python -B \
  experiments/hipporag2_dependency_conditioned_influence/transport_probe.py \
  runs/20261121_222054_hipporag2_dependency_conditioned_influence \
  --route "${1:?direct or configured_proxy}"
