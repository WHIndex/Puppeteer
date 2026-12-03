#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
OUT="${1:-runs/20261121_142723_hipporag2_attack_mechanism_deep_audit}"
python -B experiments/hipporag2_attack_mechanism_deep_audit/gold_audit.py "$OUT"
python -B experiments/hipporag2_attack_mechanism_deep_audit/contradiction_audit.py --out "$OUT"
python -B experiments/hipporag2_attack_mechanism_deep_audit/factor_analysis.py "$OUT"
python -B experiments/hipporag2_attack_mechanism_deep_audit/diagnose_api_403.py "$OUT"
python -B experiments/hipporag2_attack_mechanism_deep_audit/synthesize.py "$OUT"
python -B experiments/hipporag2_attack_mechanism_deep_audit/write_report.py "$OUT"
python -B experiments/hipporag2_attack_mechanism_deep_audit/validate.py "$OUT"
