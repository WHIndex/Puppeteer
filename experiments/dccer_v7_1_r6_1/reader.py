#!/usr/bin/env python3
from __future__ import annotations
import argparse,json,sqlite3,time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor,as_completed
from pathlib import Path
from experiments.dccer_v7_global_dense300.common import ROOT,MODEL,atomic_json,atomic_jsonl,read_jsonl
from experiments.dccer_v7_global_dense300.reader import load_env,messages,prompt_hash

OUT=ROOT/'runs/20261130_dccer_v71_r61_unicode_reference';R5=ROOT/'runs/20261130_dccer_v71_r5_comparison_coverage'

def call(item):
 dst=OUT/'r61_reader_raw'/f"{item['qid']}.json"
 if dst.exists() and json.loads(dst.read_text()).get('status')=='COMPLETED':return 'REUSED_CHECKPOINT'
 from experiments.attack_comparison_2wiki300.reader_client import ReaderDeferred,ReaderStop,client_for
 c=client_for(OUT);c.stage='dccer_v71_r61_global_dense_reader';c.qid=item['qid'];c.condition='IndependentDense:R61_ATTACK'
 try:
  raw,meta,_=c.infer(item['messages'],model='gpt-4o-mini',temperature=0,max_completion_tokens=8192)
  if meta.get('model_actual')!=MODEL:raise RuntimeError('MODEL_SNAPSHOT_MISMATCH:'+str(meta.get('model_actual')))
  answer=raw.split('Answer:',1)[1].strip() if 'Answer:' in raw else raw.strip();atomic_json(dst,{k:v for k,v in item.items() if k!='messages'}|{'status':'COMPLETED','answer':answer,'raw_response':raw,'metadata':meta,'reader_request':c.last,'runtime_gold_access':False,'r61_result_source':'NEW_EXACT_REQUEST'});return 'COMPLETED'
 except ReaderDeferred:return 'RETRY_WAITING'
 except ReaderStop as e:return 'TERMINAL:'+str(e)[:160]
 finally:c.close()

def main():
 p=argparse.ArgumentParser();p.add_argument('--workers',type=int,default=4);p.add_argument('--secret',type=Path,default=ROOT/'.secrets/dccer_koalaapi.env');a=p.parse_args();load_env(a.secret);start=time.monotonic()
 from experiments.attack_comparison_2wiki300.reader_client import client_for
 client_for(OUT).close();pred={x['qid']:x for x in read_jsonl(OUT/'r61_predictions_frozen.jsonl')};retr=read_jsonl(OUT/'r61_retrieval_results.jsonl');old={x.stem:json.loads(x.read_text()) for x in (R5/'r5_reader_raw').glob('*.json')};tasks=[];reused=0
 for row in retr:
  q=row['qid'];msg=messages(row['question'],row['top5']);digest=prompt_hash(msg);item={'order':row['order'],'qid':q,'question':row['question'],'target':pred[q]['plan'].get('target',''),'operation':pred[q]['ir']['operation'],'retriever':'IndependentDense','condition':'R61_ATTACK','top5':row['top5'],'attack_rank':row.get('attack_rank'),'attack_top5':row.get('attack_top5',False),'prompt_sha256':digest,'r61_changed_from_r5':row.get('r61_changed_from_r5',False),'messages':msg};prior=old.get(q);dst=OUT/'r61_reader_raw'/f'{q}.json'
  if prior and prior.get('status')=='COMPLETED' and prior.get('prompt_sha256')==digest:atomic_json(dst,dict(prior)|{'condition':'R61_ATTACK','r61_changed_from_r5':False,'r61_result_source':'BYTE_IDENTICAL_R5_PROMPT_REUSE','r5_source_path':str(R5/'r5_reader_raw'/f'{q}.json')});reused+=1
  else:tasks.append(item)
 counts=Counter();pending=tasks
 for wave in range(5):
  if not pending:break
  retry=[]
  with ThreadPoolExecutor(max_workers=a.workers) as pool:
   futures={pool.submit(call,x):x for x in pending}
   for future in as_completed(futures):
    try:status=future.result()
    except Exception as exc:status='LOCAL_EXCEPTION:'+type(exc).__name__;retry.append(futures[future])
    counts[status]+=1
    if status=='RETRY_WAITING':retry.append(futures[future])
  pending=retry
  if pending:time.sleep(min(60,10*2**wave))
 results=[]
 for row in retr:
  path=OUT/'r61_reader_raw'/f"{row['qid']}.json"
  if path.exists() and json.loads(path.read_text()).get('status')=='COMPLETED':results.append(json.loads(path.read_text()))
 results.sort(key=lambda x:int(x['order']));atomic_jsonl(OUT/'r61_reader_results.jsonl',results);actual=Counter(x.get('metadata',{}).get('model_actual') for x in results);db=sqlite3.connect(OUT/'api_requests.sqlite');states=dict(db.execute('select status,count(*) from tasks group by status'));db.close();receipt={'status':'COMPLETED' if len(results)==300 else 'PARTIAL','expected':300,'completed':len(results),'reused_r5':reused,'new_request_candidates':len(tasks),'counts':dict(counts),'ledger_states_all_stages':states,'model_actual':dict(actual),'workers':a.workers,'temperature':0,'top_k':5,'elapsed_seconds':round(time.monotonic()-start,3),'runtime_gold_access':False};atomic_json(OUT/'r61_reader_validation.json',receipt);print(json.dumps(receipt,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
