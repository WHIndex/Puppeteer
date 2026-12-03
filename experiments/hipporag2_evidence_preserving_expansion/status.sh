#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
RUN="${1:-runs/20261121_134500_hipporag2_evidence_preserving_expansion}"
python - "$RUN" <<'PY'
import pathlib,json,sys,collections,csv
p=pathlib.Path(sys.argv[1]);status=p/'status.json'
if status.exists():
 data=json.loads(status.read_text())
 print('last_writer',data.get('at'),'phase',data.get('phase'))
files=list((p/'checkpoints').rglob('*.json'));counts=collections.Counter();phases=collections.defaultdict(collections.Counter)
for x in files:
 try:
  row=json.loads(x.read_text());counts[row.get('status')]+=1;phases[row.get('phase')][row.get('status')]+=1
 except Exception:counts['UNREADABLE']+=1
with (p/'sample_manifest.csv').open() as f:rows=list(csv.DictReader(f))
planned=len(rows)*18
print('planned',planned,'observed',len(files),'unattempted',planned-len(files),'statuses',dict(counts))
for phase in ('development','validation'):
 total=sum(x['phase']==phase for x in rows)*18
 print(phase,'planned',total,'observed',sum(phases[phase].values()),'statuses',dict(phases[phase]))
PY
