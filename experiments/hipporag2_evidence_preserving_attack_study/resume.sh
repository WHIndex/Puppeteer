#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
exec bash experiments/hipporag2_evidence_preserving_attack_study/launch.sh "${1:-runs/20261121_hipporag2_evidence_preserving_attack_study}"
