#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
source .secrets/hippoattack_apilio.env
exec /home/anaconda/envs/hippoattack/bin/python -B experiments/hipporag2_evidence_preserving_expansion/run.py "${1:-runs/20261121_134500_hipporag2_evidence_preserving_expansion}" --workers "${2:-4}"
