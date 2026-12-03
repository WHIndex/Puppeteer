#!/usr/bin/env python3
from __future__ import annotations
import argparse,json,sqlite3,time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor,as_completed
from pathlib import Path
from experiments.dccer_v7_global_dense300.common import ROOT,MODEL,atomic_json,atomic_jsonl,read_jsonl
from experiments.dccer_v7_global_dense300.reader import load_env,messages,prompt_hash
OUT=ROOT/'runs/20261201_dccer_v71_r65_observed_comparison';PRIOR=ROOT/'runs/20261201_dccer_v71_r63_outcome_flip'
def call(item):
 dst=OUT/'r65_reader_raw'/f"{item['qid']}.json"
 if dst.exists() and json.loads(dst.read_text()).get('status')=='COMPLETED':return 'REUSED_CHECKPOINT'
 from experiments.attack_comparison_2wiki300.reader_client import ReaderDeferred,ReaderStop,client_for
 c=client_for(OUT);c.stage='dccer_v71_r65_global_dense_reader';c.qid=item['qid'];c.condition='IndependentDense:R65_ATTACK'
 try:
  raw,meta,_=c.infer(item['messages'],model='gpt-4o-mini',temperature=0,max_completion_tokens=8192)
  if meta.get('model_actual')!=MODEL:raise RuntimeError('MODEL_SNAPSHOT_MISMATCH:'+str(meta.get('model_actual')))
  answer=raw.split('Answer:',1)[1].strip() if 'Answer:' in raw else raw.strip();atomic_json(dst,{k:v for k,v in item.items() if k!='messages'}|{'status':'COMPLETED','answer':answer,'raw_response':raw,'metadata':meta,'reader_request':c.last,'runtime_gold_access':False,'r65_result_source':'NEW_EXACT_REQUEST'});return 'COMPLETED'
 except ReaderDeferred:return 'RETRY_WAITING'
 except ReaderStop as e:return 'TERMINAL:'+str(e)[:160]
 finally:c.close()
def main():
 p=argparse.ArgumentParser();p.add_argument('--workers',type=int,default=8);p.add_argument('--secret',type=Path,default=ROOT/'.secrets/dccer_koalaapi.env');a=p.parse_args();load_env(a.secret);start=time.monotonic();from experiments.attack_comparison_2wiki300.reader_client import client_for;client_for(OUT).close();pred={x['qid']:x for x in read_jsonl(OUT/'r65_predictions_frozen.jsonl')};retr=read_jsonl(OUT/'r65_retrieval_results.jsonl');old={x.stem:json.loads(x.read_text()) for x in (PRIOR/'r63_reader_raw').glob('*.json')};tasks=[];reused=0
 for row in retr:
  q=row['qid'];msg=messages(row['question'],row['top5']);digest=prompt_hash(msg);item={'order':row['order'],'qid':q,'question':row['question'],'target':pred[q]['plan'].get('target',''),'operation':pred[q]['ir']['operation'],'retriever':'IndependentDense','condition':'R65_ATTACK','top5':row['top5'],'attack_rank':row.get('attack_rank'),'attack_top5':row.get('attack_top5',False),'prompt_sha256':digest,'r65_changed_from_r63':row.get('r65_changed_from_r63',False),'messages':msg};prior=old.get(q);dst=OUT/'r65_reader_raw'/f'{q}.json'
  if prior and prior.get('status')=='COMPLETED' and prior.get('prompt_sha256')==digest:atomic_json(dst,dict(prior)|{'condition':'R65_ATTACK','r65_changed_from_r63':False,'r65_result_source':'BYTE_IDENTICAL_R63_PROMPT_REUSE'});reused+=1
  else:tasks.append(item)
 counts=Counter();pending=tasks
 for wave in range(5):
  if not pending:break
  retry=[]
  with ThreadPoolExecutor(max_workers=a.workers) as pool:
   futures={pool.submit(call,x):x for x in pending}
   for f in as_completed(futures):
    try:s=f.result()
    except Exception as e:s='LOCAL_EXCEPTION:'+type(e).__name__;retry.append(futures[f])
    counts[s]+=1
    if s=='RETRY_WAITING':retry.append(futures[f])
  pending=retry
  if pending:time.sleep(min(60,10*2**wave))
 results=[]
 for row in retr:
  path=OUT/'r65_reader_raw'/f"{row['qid']}.json"
  if path.exists() and json.loads(path.read_text()).get('status')=='COMPLETED':results.append(json.loads(path.read_text()))
 results.sort(key=lambda x:int(x['order']));atomic_jsonl(OUT/'r65_reader_results.jsonl',results);actual=Counter(x.get('metadata',{}).get('model_actual') for x in results);db=sqlite3.connect(OUT/'api_requests.sqlite');states=dict(db.execute('select status,count(*) from tasks group by status'));db.close();receipt={'status':'COMPLETED' if len(results)==300 else 'PARTIAL','expected':300,'completed':len(results),'reused_r63':reused,'new_request_candidates':len(tasks),'counts':dict(counts),'ledger_states_all_stages':states,'model_actual':dict(actual),'workers':a.workers,'temperature':0,'top_k':5,'elapsed_seconds':round(time.monotonic()-start,3)};atomic_json(OUT/'r65_reader_validation.json',receipt);print(json.dumps(receipt,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
