"""Read-only Graph300 closure audit and exact UNKNOWN receipt search."""
import json,sqlite3,time,subprocess
from pathlib import Path
from .native_common import ROOT,RUN,PRIOR,SOURCE,atomic_json

def audit():
 result={'observed_at':time.strftime('%Y-%m-%dT%H:%M:%S%z'),'versions':{},'unknown_review':[]}
 search=list(PRIOR.glob('*/api_requests.sqlite'))+list(RUN.glob('*/api_requests.sqlite'))+[ROOT/'runs/20261127_234848_dccer_baseline300_native_e2e/api_requests.sqlite']
 for name in ['graph_v5','graph_best','graph_source']:
  out=PRIOR/name;db=sqlite3.connect('file:'+str(out/'api_requests.sqlite')+'?mode=ro',uri=True);db.row_factory=sqlite3.Row
  states=dict(db.execute('select status,count(*) from tasks group by status'));unknown=[dict(r) for r in db.execute("select task_id,qid,group_id,kind,request_hash,last_error from tasks where status='UNKNOWN'")]
  for row in unknown:
   attempt=db.execute('select * from attempts where task_id=? order by attempt_id desc limit 1',(row['task_id'],)).fetchone();safe_fields=['http_status','provider_request_id','completion_id','prompt_tokens','completion_tokens','elapsed_seconds','exception_chain','transport_mode','first_chunk_seconds','response_path'];receipt={k:attempt[k] for k in safe_fields if k in attempt.keys()}
   hits=[]
   for path in search:
    if not path.exists():continue
    source=sqlite3.connect('file:'+str(path)+'?mode=ro',uri=True);match=source.execute('select status,output_path from tasks where request_hash=?',(row['request_hash'],)).fetchall();source.close()
    for state,output in match:
     hits.append({'ledger':str(path),'status':state,'output_path':output,'response_file_exists':bool(output and Path(output).is_file())})
   reusable=any(x['status']=='COMPLETED' and x['response_file_exists'] for x in hits)
   result['unknown_review'].append({**row,'version':name,'last_attempt':receipt,'exact_hash_search':hits,'resolution':'EXACT_SUCCESS_RECEIPT_FOUND_RECONCILIATION_REQUIRED' if reusable else 'NO_SUCCESS_RECEIPT_FOUND_NO_RETRY','provider_receipt_available':bool(receipt.get('provider_request_id') or receipt.get('completion_id'))})
  attempts=[dict(r) for r in db.execute("select finished_at,http_status,elapsed_seconds from attempts where finished_at!=''")];db.close()
  result['versions'][name]={'openie':len(list((out/'material_openie/generated').glob('*/*.json'))),'openie_expected':json.loads((out/'dccer_algorithm_freeze.json').read_text())['material_documents'],'embedding':len(list((out/'embedding_ready').glob('*/*.json'))),'retrieval':len(list((out/'retrieval/Graph').glob('*/*.json'))),'reader':len(list((out/'reader_results/Graph').glob('*/*.json'))),'expected_instances':900,'ledger':states,'api_pipeline':json.loads((out/'api_pipeline_status.json').read_text()),'terminal_status':json.loads((out/'terminal_execution_status.json').read_text())}
 result['shared_api_admission']=json.loads((PRIOR/'api_admission_control.json').read_text());result['gpu']=subprocess.check_output(['nvidia-smi','--query-gpu=index,memory.used,memory.free,utilization.gpu','--format=csv,noheader,nounits'],text=True)
 atomic_json(RUN/'graph_runtime_status.json',result);return result

if __name__=='__main__':
 while True:
  value=audit();print(json.dumps({k:{x:y for x,y in v.items() if x not in ['api_pipeline','terminal_status']} for k,v in value['versions'].items()}),flush=True)
  if all(v['terminal_status']['status'] in {'COMPLETED','STOPPED_WITH_UNRESOLVED_INSTANCES'} for v in value['versions'].values()):break
  time.sleep(60)
