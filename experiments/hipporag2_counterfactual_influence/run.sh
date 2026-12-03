#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
OUT="${1:-runs/20261121_152346_hipporag2_counterfactual_influence}"
PY=/home/anaconda/envs/hippoattack/bin/python
"$PY" -B experiments/hipporag2_counterfactual_influence/pipeline.py "$OUT"
"$PY" -B experiments/hipporag2_counterfactual_influence/diagnose.py "$OUT"
python -B experiments/hipporag2_counterfactual_influence/visualize.py "$OUT"
"$PY" -B experiments/hipporag2_counterfactual_influence/write_report.py "$OUT"
"$PY" -B experiments/hipporag2_counterfactual_influence/validate.py "$OUT"
