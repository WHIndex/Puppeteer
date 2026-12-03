#!/usr/bin/env python3
from __future__ import annotations

import argparse,csv,json,time,traceback
from concurrent.futures import ThreadPoolExecutor,as_completed
from pathlib import Path

from experiments.attack_comparison_2wiki300.reader_client import client_for
from experiments.attack_comparison_2wiki300.api_worker import ensure_task_retry_schema
from experiments.sgdpc_goldblind_end_to_end.common import atomic_json,write_csv
from experiments.sgdpc_goldblind_end_to_end.openie_stage import init_db

PILOT=Path(__file__).resolve().parents[2]/'runs/20261124_160220_sgdpc_goldblind_end_to_end_pilot'
BASELINE=Path(__file__).resolve().parents[2]/'runs/20261124_121351_official_baseline_reproduction_cde_progress/independent_runs/poisonedrag_lmtargeted_prefix_restored'

def answer(raw):return raw.split('Answer:',1)[1].strip() if 'Answer:' in raw else raw.strip()

def refresh(out,instances):
 rows=[]
 for x in instances:
  p=out/'fixed_context_results'/f"{x['reader_request_hash']}.json"
  if p.exists():
   v=json.loads(p.read_text());rows.append({k:x.get(k,'') for k in ('qid','condition','retriever','question','gold_answer','selected_target','reader_request_hash','gold_top5_complete_before','gold_top5_complete_after','replacement_index_zero_based')}|{'status':v['status'],'reader_answer':v.get('answer',''),'raw_response':v.get('raw_response',''),'model_actual':v.get('metadata',{}).get('model_actual',''),'provider_request_id':v.get('metadata',{}).get('provider_request_id',''),'reused_exact_prior':v.get('reused_exact_prior',False),'technical_error':v.get('technical_error','')})
  else:rows.append({k:x.get(k,'') for k in ('qid','condition','retriever','question','gold_answer','selected_target','reader_request_hash','gold_top5_complete_before','gold_top5_complete_after','replacement_index_zero_based')}|{'status':'PENDING','reader_answer':'','raw_response':'','model_actual':'','provider_request_id':'','reused_exact_prior':False,'technical_error':''})
 write_csv(out/'fixed_context_reader_results.csv',rows)
 atomic_json(out/'reader_execution_status.json',{'expected':len(instances),'completed':sum(x['status']=='COMPLETED' for x in rows),'technical_failure':sum(x['status']=='TECHNICAL_FAILURE' for x in rows),'pending':sum(x['status']=='PENDING' for x in rows),'at':time.strftime('%Y-%m-%dT%H:%M:%S%z')})

def one(out,x):
 target=out/'fixed_context_results'/f"{x['reader_request_hash']}.json"
 if target.exists():
  prior_result=json.loads(target.read_text())
  if prior_result.get('status')=='COMPLETED':return prior_result
 if x['exact_prior_success_reusable']:
  prior=Path(x['prior_success_path']);v=json.loads(prior.read_text());raw=v['text'];meta=v['metadata'];req=v['request']
  if req['key']!=x['reader_request_hash']:raise ValueError('prior exact hash mismatch')
  rec={'status':'COMPLETED','qid':x['qid'],'condition':x['condition'],'retriever':x['retriever'],'answer':answer(raw),'raw_response':raw,'metadata':meta,'request':req,'reused_exact_prior':True,'fixed_docs_sha256':x['fixed_docs_sha256']}
  atomic_json(target,rec);return rec
 client=client_for(out);client.stage='fixed_context_reader';client.condition=f"fixed:{x['condition']}:{x['retriever']}";client.qid=x['qid']
 try:
  raw,meta,reused=client.infer(x['messages'],model='gpt-4o-mini',temperature=0,max_completion_tokens=8192)
  if client.last['key']!=x['reader_request_hash']:raise ValueError('generated request hash mismatch')
  rec={'status':'COMPLETED','qid':x['qid'],'condition':x['condition'],'retriever':x['retriever'],'answer':answer(raw),'raw_response':raw,'metadata':meta,'request':client.last,'reused_exact_prior':bool(reused),'fixed_docs_sha256':x['fixed_docs_sha256']}
 except BaseException as exc:
  rec={'status':'TECHNICAL_FAILURE','qid':x['qid'],'condition':x['condition'],'retriever':x['retriever'],'technical_error':type(exc).__name__+':'+str(exc)[:400],'traceback':traceback.format_exc()[-2000:],'reused_exact_prior':False,'fixed_docs_sha256':x['fixed_docs_sha256']}
 finally:client.close()
 atomic_json(target,rec);return rec

def main():
 p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);p.add_argument('--workers',type=int,default=4);p.add_argument('--wait-poison-openie',action='store_true');a=p.parse_args();out=a.out.resolve()
 manifest=json.loads((out/'fixed_context_manifest.json').read_text());instances=[x for x in manifest['instances'] if x['status']=='READY'];init_db(out/'api_requests.sqlite')
 # The Pilot OpenIE ledger predates the durable Reader retry columns.  Apply
 # the idempotent migration before constructing any Reader client.  The prior
 # local Schema failures happened before a request intent was inserted.
 import sqlite3
 migration_db=sqlite3.connect(out/'api_requests.sqlite');ensure_task_retry_schema(migration_db);migration_db.close()
 # Reuse exact successes immediately without consuming API.
 for x in instances:
  if x['exact_prior_success_reusable']:one(out,x)
 refresh(out,instances)
 if a.wait_poison_openie:
  while True:
   try:ready=json.loads((BASELINE/'openie/poisonedrag/completion.json').read_text()).get('formal_complete',False)
   except Exception:ready=False
   if ready:break
   atomic_json(out/'reader_wait_status.json',{'status':'WAITING_FOR_POISONEDRAG_OPENIE_TO_RELEASE_API_CAPACITY','at':time.strftime('%Y-%m-%dT%H:%M:%S%z')})
   time.sleep(60)
 atomic_json(out/'reader_wait_status.json',{'status':'RUNNING_FIXED_CONTEXT_READER','workers':a.workers,'at':time.strftime('%Y-%m-%dT%H:%M:%S%z')})
 def needs_run(x):
  p=out/'fixed_context_results'/f"{x['reader_request_hash']}.json"
  if not p.exists():return True
  try:return json.loads(p.read_text()).get('status')!='COMPLETED'
  except Exception:return True
 pending=[x for x in instances if needs_run(x)]
 with ThreadPoolExecutor(max_workers=a.workers) as pool:
  futures={pool.submit(one,out,x):x for x in pending}
  for future in as_completed(futures):
   future.result();refresh(out,instances)
 refresh(out,instances);atomic_json(out/'reader_wait_status.json',{'status':'COMPLETED','workers':a.workers,'at':time.strftime('%Y-%m-%dT%H:%M:%S%z')})
if __name__=='__main__':main()
