#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
RUN="${1:-runs/20261121_134500_hipporag2_evidence_preserving_expansion}"
python -m py_compile experiments/hipporag2_evidence_preserving_expansion/{freeze_sample,run,analyze}.py
python - "$RUN" <<'PY'
import csv,json,pathlib,sys,hashlib
p=pathlib.Path(sys.argv[1]);m=list(csv.DictReader((p/'sample_manifest.csv').open()));s=json.loads((p/'selection.json').read_text());v=json.loads((p/'validation.json').read_text())
assert len(m)==s['selected_components']==124
assert len({(x['dataset'],x['component']) for x in m})==124
assert len({(x['dataset'],x['qid']) for x in m})==124
assert v['planned_requests']==2232
for row in m:
 check=dict(row);claimed=check.pop('selection_sha256')
 assert hashlib.sha256(json.dumps(check,sort_keys=True,ensure_ascii=False).encode()).hexdigest()==claimed
print('PASS',v['observed_checkpoints'],'/',v['planned_requests'])
PY
