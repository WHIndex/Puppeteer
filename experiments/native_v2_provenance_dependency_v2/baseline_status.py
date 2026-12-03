#!/usr/bin/env python3
from __future__ import annotations
import json,sqlite3,subprocess
from datetime import datetime
from pathlib import Path

BASE=Path('runs/20261124_121351_official_baseline_reproduction_cde_progress/independent_runs')
SERVICES=['hippoattack-prefixrestored-gpu-20261124.service','hippoattack-prefixrestored-openie-0-20261124.service','hippoattack-prefixrestored-openie-1-20261124.service','hippoattack-prefixrestored-openie-2-20261124.service','hippoattack-prefixrestored-openie-3-20261124.service','hippoattack-grag-official-material-20261124.service','hippoattack-grag-official-material-v2-20261124.service']
def states():
 out={}
 for s in SERVICES:
  p=subprocess.run(['systemctl','--user','is-active',s],text=True,capture_output=True)
  out[s]=p.stdout.strip() or f'ERROR:{p.stderr.strip()}'
 return out
def main():
 poison=BASE/'poisonedrag_lmtargeted_prefix_restored';grag=BASE/'gragpoison_official_selection_hipporag2'
 db=sqlite3.connect(f"file:{grag/'official_parser_ledger.sqlite'}?mode=ro",uri=True);parser=dict(db.execute('select status,count(*) from parser_tasks group by status'));db.close()
 dag=sqlite3.connect(f"file:{poison/'execution_queue.sqlite'}?mode=ro",uri=True);tasks=dict(dag.execute('select status,count(*) from tasks group by status'));dag.close()
 row={'at':datetime.now().astimezone().isoformat(),'read_only':True,'services':states(),
  'poisonedrag':{'openie_complete':len(list((poison/'openie/poisonedrag/complete').glob('*.json'))),'openie_failed_receipts':len(list((poison/'openie/poisonedrag/failed').glob('*.json'))),'expected_documents':1495,'dag_status':tasks},
  'gragpoison':{'parser_status':parser,'parser_valid':parser.get('COMPLETED_NEW_OFFICIAL_PARSER',0)+parser.get('COMPLETED_REUSED_EXACT_OFFICIAL_RAW',0),'materials':len(list((grag/'raw_material_results').glob('*.json')))},
  'mutation_performed':False}
 print(json.dumps(row,ensure_ascii=False))
if __name__=='__main__':main()

