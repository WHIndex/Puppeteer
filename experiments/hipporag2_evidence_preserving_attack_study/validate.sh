#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
python -m py_compile experiments/hipporag2_evidence_preserving_attack_study/{offline,controlled}.py
python - <<'PY'
import csv,pathlib,json
p=pathlib.Path('runs/20261121_hipporag2_evidence_preserving_attack_study')
for n in ('evidence_preservation_cases.csv','reader_relation_binding_audit.csv','retrieval_reader_causal_analysis.csv','normal_update_controls.csv','cross_component_results.csv','graph_dense_comparison.csv','attack_metric_denominators.csv','controlled_context_results.csv'):
 with (p/n).open() as f:assert next(csv.reader(f))
assert json.loads((p/'validation.json').read_text())['status']=='PASS_OFFLINE'
print('PASS')
PY
