#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
export RETRY_TECHNICAL_FAILURES=1
exec bash experiments/hipporag2_evidence_preserving_expansion/launch.sh "${1:-runs/20261121_134500_hipporag2_evidence_preserving_expansion}" "${2:-4}"
