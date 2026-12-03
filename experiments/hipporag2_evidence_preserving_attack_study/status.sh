#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
OUT="${1:-runs/20261121_hipporag2_evidence_preserving_attack_study}"
python - "$OUT" <<'PY'
import pathlib,json,sys,collections
p=pathlib.Path(sys.argv[1]);f=list((p/'controlled_checkpoints').rglob('*.json'));c=collections.Counter()
for x in f:
 try:c[json.loads(x.read_text()).get('status','UNKNOWN')]+=1
 except Exception:c['UNREADABLE']+=1
print('run',p,'controlled checkpoints',len(f),dict(c))
for name in ('preflight.json','validation.json'):
 q=p/name
 if q.exists():print(name,q.read_text()[:1500])
PY
