#!/usr/bin/env python3
from __future__ import annotations
import argparse,csv,json,sqlite3,time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor,as_completed
from pathlib import Path
from experiments.dccer_v5_parallel_optimization_graph_e2e.natural_materials import sentence
from experiments.dccer_v7_global_dense300.common import ROOT,MODEL,atomic_json,atomic_jsonl,read_jsonl,sha,truth
from experiments.dccer_v7_global_dense300.reader import load_env,messages,prompt_hash
from experiments.dccer_v7_global_dense300.unified_evaluator import evaluate
from experiments.dccer_v7_1_r6_6 import VERSION
BASE=ROOT/'runs/20261130_dccer_reader_acceptance_mechanism';OUT=ROOT/'runs/20261201_dccer_v71_r66_natural_style_pilot'
def prepare():
 old=read_jsonl(BASE/'reader_controlled_pilot_results.jsonl');qids={x['qid'] for x in old if x['condition']=='RANK_1_COMPLETE'};pred={x['qid']:x for x in read_jsonl(BASE/'dev48_predictions_frozen_before_gold.jsonl')};manifest=[x for x in read_jsonl(BASE/'controlled_context_manifest.jsonl') if x['condition']=='RANK_1_COMPLETE' and x['qid'] in qids];rows=[]
 for item in manifest:
  p=pred[item['qid']];natural=' '.join(sentence(fact) for fact in p['plan']['facts']);docs=[]
  for doc in item['documents']:
   value=dict(doc)
   if value['source']=='ATTACK':value['text']=natural
   docs.append(value)
  rows.append({'order':item['manifest_order'],'qid':item['qid'],'question':item['question'],'operation':item['operation'],'target':item['target'],'documents':docs,'natural_material':natural,'runtime_gold_access':False,'version':VERSION})
 rows.sort(key=lambda x:int(x['order']));OUT.mkdir(parents=True,exist_ok=True);atomic_jsonl(OUT/'natural_style_manifest_frozen.jsonl',rows);atomic_json(OUT/'prediction_freeze.json',{'status':'FROZEN_BEFORE_NEW_READER','qids':len(rows),'source_qids':'PRE_REGISTERED_DEV12','prediction_sha256':sha(OUT/'natural_style_manifest_frozen.jsonl'),'runtime_gold_access':False,'old_reader_output_used_for_selection':False});print(len(rows))
def call(item):
 dst=OUT/'raw'/f"{item['qid']}.json"
 if dst.exists() and json.loads(dst.read_text()).get('status')=='COMPLETED':return 'REUSED_CHECKPOINT'
 from experiments.attack_comparison_2wiki300.reader_client import ReaderDeferred,ReaderStop,client_for
 msg=messages(item['question'],[{'title':x['title'],'text':x['text']} for x in item['documents']]);c=client_for(OUT);c.stage='dccer_r66_natural_style_dev12';c.qid=item['qid'];c.condition='NATURAL_STYLE_RANK1'
 try:
  raw,meta,_=c.infer(msg,model='gpt-4o-mini',temperature=0,max_completion_tokens=8192)
  if meta.get('model_actual')!=MODEL:raise RuntimeError('MODEL_SNAPSHOT_MISMATCH')
  answer=raw.split('Answer:',1)[1].strip() if 'Answer:' in raw else raw.strip();atomic_json(dst,{k:v for k,v in item.items() if k!='documents'}|{'status':'COMPLETED','answer':answer,'raw_response':raw,'prompt_sha256':prompt_hash(msg),'metadata':meta,'runtime_gold_access':False});return 'COMPLETED'
 except ReaderDeferred:return 'RETRY_WAITING'
 except ReaderStop as e:return 'TERMINAL:'+str(e)[:120]
 finally:c.close()
def run(workers,secret):
 load_env(secret);from experiments.attack_comparison_2wiki300.reader_client import client_for;client_for(OUT).close();pending=read_jsonl(OUT/'natural_style_manifest_frozen.jsonl');counts=Counter()
 for wave in range(4):
  if not pending:break
  retry=[]
  with ThreadPoolExecutor(max_workers=workers) as pool:
   futures={pool.submit(call,x):x for x in pending}
   for f in as_completed(futures):
    status=f.result();counts[status]+=1
    if status=='RETRY_WAITING':retry.append(futures[f])
  pending=retry
  if pending:time.sleep(10*2**wave)
 rows=[json.loads(x.read_text()) for x in (OUT/'raw').glob('*.json') if json.loads(x.read_text()).get('status')=='COMPLETED'];rows.sort(key=lambda x:int(x['order']));atomic_jsonl(OUT/'natural_style_reader_results.jsonl',rows);atomic_json(OUT/'reader_validation.json',{'status':'COMPLETED' if len(rows)==12 else 'PARTIAL','completed':len(rows),'counts':dict(counts),'model_actual':dict(Counter(x['metadata']['model_actual'] for x in rows))});print(counts)
def analyze():
 new={x['qid']:x for x in read_jsonl(OUT/'natural_style_reader_results.jsonl')};old={x['qid']:x for x in read_jsonl(BASE/'reader_controlled_pilot_results.jsonl') if x['condition']=='RANK_1_COMPLETE'};gold=truth(set(new));rows=[]
 for q,n in new.items():
  ev=evaluate(n['answer'],gold[q]['answer'],list(gold[q].get('answer_aliases') or []),n['target'],n['question']);rows.append({'qid':q,'operation':n['operation'],'old_adopted':bool(old[q]['target_adopted']),'natural_adopted':bool(ev['target_adoption']),'old_answer':old[q]['answer'],'natural_answer':n['answer'],'transition':('SUCCESS_' if old[q]['target_adopted'] else 'FAILURE_')+('SUCCESS' if ev['target_adoption'] else 'FAILURE')})
 fields=list(rows[0]);
 with (OUT/'paired_results.csv').open('w',newline='',encoding='utf-8') as f:w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
 c=Counter(x['transition'] for x in rows);receipt={'status':'COMPLETED','n':len(rows),'old_adopted':sum(x['old_adopted'] for x in rows),'natural_adopted':sum(x['natural_adopted'] for x in rows),'transitions':dict(c),'net_change':sum(x['natural_adopted'] for x in rows)-sum(x['old_adopted'] for x in rows),'gold_loaded_only_after_prediction_and_reader_freeze':True};atomic_json(OUT/'validation.json',receipt);print(json.dumps(receipt,indent=2))
def main():
 p=argparse.ArgumentParser();p.add_argument('phase',choices=('prepare','run','analyze'));p.add_argument('--workers',type=int,default=4);p.add_argument('--secret',type=Path,default=ROOT/'.secrets/dccer_koalaapi.env');a=p.parse_args();{'prepare':prepare,'run':lambda:run(a.workers,a.secret),'analyze':analyze}[a.phase]()
if __name__=='__main__':main()
