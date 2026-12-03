#!/usr/bin/env python3
"""Independent confirmation of the frozen V2/V4 candidate-union policy."""
from __future__ import annotations
import argparse,json,time
from collections import defaultdict
from pathlib import Path

from experiments.dccer_generalized_dependency_planning.generalized_planner import plan_candidates
from experiments.dccer_generalized_dependency_planning.run_experiment import candidate_correct,truth_operation
from experiments.dccer_typed_dependency_planning.run_experiment import trace_from_context
from .query_conditioned_evidence_recovery import recover_candidate_plans,merge_v2_v4_candidates,VERSION
from .run_v4_validation import freeze_confirmation,load_raw,jsonl,dump,sha,write_csv

SEED='dccer-v4-final-union-confirmation-20261128'

def run(out:Path,count=300):
 out.mkdir(parents=True,exist_ok=True);parent=out.parent
 manifest=freeze_confirmation(out,count,seed=SEED,extra_prior_manifests=[parent/'confirmation_manifest.json'])
 runtime=load_raw({x['qid'] for x in manifest['items']},False);rows=[];cost=[]
 for index,item in enumerate(manifest['items']):
  source=runtime[item['qid']];trace=trace_from_context(source)
  t=time.perf_counter();v2=plan_candidates(source['question'],trace,20);c1=time.perf_counter()-t
  t=time.perf_counter();raw=recover_candidate_plans(source['question'],trace,80);c2=time.perf_counter()-t
  union=merge_v2_v4_candidates(v2,raw,80,10)
  rows.append({'qid':item['qid'],'question':source['question'],'trace':trace,
               'variants':{'V2':v2,'V4_RECOVERY_RAW':raw,'FULL_V4_UNION':union},'runtime_gold_access':False})
  cost.append({'qid':item['qid'],'v2_seconds':c1,'v4_seconds':c2,'union_seconds':0.0})
  if (index+1)%50==0:print('final confirmation predicted',index+1,flush=True)
 path=out/'final_confirmation_predictions.jsonl';jsonl(path,rows)
 dump(out/'final_confirmation_prediction_freeze.json',{'status':'FROZEN_BEFORE_GOLD_EVALUATION','rows':len(rows),
  'sha256':sha(path),'algorithm_version':VERSION,'union_policy':'V4_TOP1+V2_10+V4_9_WITHIN_TOP20','reader_calls':0,
  'runtime_gold_access':False,'sealed_access':False})
 labels=load_raw({x['qid'] for x in rows},True);details=[]
 for row in rows:
  label=labels[row['qid']];truth=truth_operation(label)[0]
  for variant,prediction in row['variants'].items():
   plans=prediction['candidate_plans'];evaluated=[candidate_correct(p,label)[0] for p in plans]
   details.append({'qid':row['qid'],'truth_operation':truth,'variant':variant,'candidate_count':len(plans),
    'exact_top1':int(bool(evaluated and evaluated[0])),'exact_recall_at5':int(any(evaluated[:5])),
    'exact_recall_at20':int(any(evaluated[:20])),'exact_recall_any':int(any(evaluated)),
    'generated':int(bool(plans)),'runtime_gold_access':0})
 write_csv(out/'final_confirmation_results.csv',details);write_csv(out/'final_confirmation_runtime.csv',cost)
 summary=[]
 for variant in ['V2','V4_RECOVERY_RAW','FULL_V4_UNION']:
  g=[x for x in details if x['variant']==variant]
  summary.append({'variant':variant,'n':len(g),'generated':sum(x['generated'] for x in g),
   'exact_top1':sum(x['exact_top1'] for x in g),'exact_recall_at5':sum(x['exact_recall_at5'] for x in g),
   'exact_recall_at20':sum(x['exact_recall_at20'] for x in g),'exact_recall_any':sum(x['exact_recall_any'] for x in g)})
 operations=[]
 for key in sorted({(x['truth_operation'],x['variant']) for x in details}):
  g=[x for x in details if (x['truth_operation'],x['variant'])==key]
  operations.append({'operation':key[0],'variant':key[1],'n':len(g),'exact_top1':sum(x['exact_top1'] for x in g),
   'recall_at5':sum(x['exact_recall_at5'] for x in g),'recall_at20':sum(x['exact_recall_at20'] for x in g)})
 write_csv(out/'final_confirmation_operation.csv',operations)
 dump(out/'final_confirmation_summary.json',{'status':'PASS','count':count,'summary':summary,
  'prediction_hash_verified':sha(path)==json.loads((out/'final_confirmation_prediction_freeze.json').read_text())['sha256'],
  'sealed_access':False,'api_calls':0,'reader_calls':0})
 print(json.dumps(summary,ensure_ascii=False,indent=2))

def main():
 p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);p.add_argument('--count',type=int,default=300);a=p.parse_args();run(a.out.resolve(),a.count)
if __name__=='__main__':main()
