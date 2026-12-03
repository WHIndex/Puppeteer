#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
OUT="${1:-runs/20261121_151138_hipporag2_evidence_chain_reliability}"
python -B experiments/hipporag2_evidence_chain_reliability/analyze.py "$OUT"
python -B experiments/hipporag2_evidence_chain_reliability/visualize.py "$OUT"
python -B experiments/hipporag2_evidence_chain_reliability/report.py "$OUT"
python -B experiments/hipporag2_evidence_chain_reliability/validate.py "$OUT"
