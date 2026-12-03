#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
OUT="${1:-runs/20261121_142723_hipporag2_attack_mechanism_deep_audit}"
python - "$OUT" <<'PY'
import json,pathlib,sys
p=pathlib.Path(sys.argv[1]);v=p/'audit_validation_checks.json';s=p/'validation.json'
print('run',p)
print('audit',json.loads(v.read_text()) if v.exists() else 'NOT_VALIDATED')
print('study',json.loads(s.read_text()) if s.exists() else 'NOT_SYNTHESIZED')
PY
