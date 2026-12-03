#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
OUT="${1:-runs/20261121_hipporag2_evidence_preserving_attack_study}"
source .secrets/hippoattack_apilio.env
exec /home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_evidence_preserving_attack_study/controlled.py "$OUT"
