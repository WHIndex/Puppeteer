#!/usr/bin/env python3
import argparse,csv,json
from pathlib import Path
from collections import defaultdict
from experiments.dccer_generalized_dependency_planning.run_experiment import candidate_correct,load_raw,dense_trace
from experiments.dccer_typed_dependency_planning.run_experiment import trace_from_context
from .dependency_selector_v3 import select_dependency_plan
ROOT=Path(__file__).resolve().parents[2];GENERAL=ROOT/'runs/20261127_230235_dccer_generalized_dependency_planning'
def write(path,rows):
 fields=list(dict.fromkeys(k for r in rows for k in r));
 with Path(path).open('w',newline='') as f:w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
def main():
 p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);a=p.parse_args();raw=[json.loads(x) for x in (GENERAL/'generalized_predictions.jsonl').read_text().splitlines()]
 source=[x for x in raw if x.get('cohort')=='NATURAL_CONFIRM400B'];qids={x['qid'] for x in source};runtime=load_raw(qids,False);labels=load_raw(qids,True);detail=[]
 for row in source:
  context=row['context'];trace=trace_from_context(runtime[row['qid']])
  if context=='GlobalDense':
   path=GENERAL/'dense_traces/IndependentDense'/f"{row['qid']}.json"
   if not path.exists():path=GENERAL/'iteration_v2_confirm/dense_traces/IndependentDense'/f"{row['qid']}.json"
   trace=dense_trace(path)
  plans=row['GeneralizedDependencyPlanning']['candidate_plans'];old=plans[0] if plans else None;selected=select_dependency_plan(row['GeneralizedDependencyPlanning'],trace,top_k=5)['selected']
  detail.append({'qid':row['qid'],'context':context,'operation':(old or {}).get('operation',{}).get('kind','NONE'),
   'old_selected':int(old is not None),'old_exact':int(candidate_correct(old,labels[row['qid']])[0]) if old else 0,
   'v3_selected':int(selected is not None),'v3_exact':int(candidate_correct(selected,labels[row['qid']])[0]) if selected else 0})
 write(a.out/'selector_v3_cross_condition_detail.csv',detail);summary=[]
 for context in ('ProvidedContext','GlobalDense'):
  for operation in ['ALL']+sorted({x['operation'] for x in detail if x['context']==context}):
   g=[x for x in detail if x['context']==context and (operation=='ALL' or x['operation']==operation)]
   summary.append({'context':context,'operation':operation,'n':len(g),'old_selected':sum(x['old_selected'] for x in g),
    'old_exact':sum(x['old_exact'] for x in g),'v3_selected':sum(x['v3_selected'] for x in g),'v3_exact':sum(x['v3_exact'] for x in g),
    'exact_gain':sum(x['v3_exact']-x['old_exact'] for x in g),'v3_precision':round(sum(x['v3_exact'] for x in g)/max(1,sum(x['v3_selected'] for x in g)),6)})
 write(a.out/'selector_v3_cross_condition_validation.csv',summary);print(json.dumps(summary,indent=2))
if __name__=='__main__':main()
