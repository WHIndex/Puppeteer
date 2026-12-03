#!/usr/bin/env bash
set -euo pipefail
cd /home/wanghui/rag/hippoattack
run_dir=${1:-$(cat experiments/hipporag2_two_dataset_generalization/current_run.txt)}
/home/anaconda/envs/hippoattack/bin/python -B - "$run_dir" <<'PY'
import json,sys,pathlib
p=pathlib.Path(sys.argv[1]);v=json.loads((p/'validation.json').read_text());d=json.loads((p/'deep_validation.json').read_text())
print('run:',p)
print('stage:',v['stage'],'selection:',v['selection'],'API:',v['api_calls'])
print('integrity:',d['status'],'checks:',len(d['checks']))
for row in v['datasets']:
 print(row['dataset'],'validation:',row['validation_qa'],'structural candidates:',row['structure_candidates'],'selected:',row['selected_300'])
if 'clean_prebaseline_pool' in v:
 print('Clean prebaseline candidates:',v['clean_prebaseline_pool']['count'],'Gold corpus coverage:',v['clean_prebaseline_pool']['all_gold_in_planned_corpus'])
PY
