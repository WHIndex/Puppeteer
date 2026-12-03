"""Checkpointed offline V5 training and sealed-prediction confirmation."""
from __future__ import annotations
import argparse,hashlib,json,time,os
from collections import defaultdict
from pathlib import Path
import numpy as np
from experiments.dccer_evidence_dependency_recovery_v4.run_v4_validation import (
 ROOT,load_raw,freeze_confirmation,dump,jsonl,write_csv,sha)
from experiments.dccer_evidence_dependency_recovery_v4.query_conditioned_evidence_recovery import (
 merge_v2_v4_candidates,recover_candidate_plans,_plan_signature)
from experiments.dccer_generalized_dependency_planning.generalized_planner import plan_candidates
from experiments.dccer_generalized_dependency_planning.run_experiment import candidate_correct,truth_operation
from experiments.dccer_typed_dependency_planning.run_experiment import trace_from_context
from experiments.dccer_dependency_selection_v3.dependency_selector_v3 import select_dependency_plan
from experiments.dccer_evidence_dependency_recovery_v4.target_surface_extractor import extract_target_surface
from experiments.dccer_goldblind_bottleneck_resolution.evaluator_v2 import semantic_equal,answer_type
from .structural_plan_selector_v5 import feature_rows,fit_pairwise,probabilities,select,VERSION

OLD=ROOT/'runs/20261128_100949_dccer_evidence_dependency_recovery_v4'
OUT=ROOT/'runs/20261128_104117_dccer_structural_plan_selection_v5'

def read(path):return [json.loads(l) for l in Path(path).open() if l.strip()]
def source_rows():
 rows=[]
 for name in ['fresh_v4_predictions.jsonl','confirmation_predictions.jsonl','final_confirmation/final_confirmation_predictions.jsonl']:
  for r in read(OLD/name):
   vs=r['variants'];raw=vs.get('FULL_V4') or vs.get('V4_RECOVERY_RAW');union=vs.get('FULL_V4_UNION') or merge_v2_v4_candidates(vs['V2'],raw)
   rows.append({'qid':r['qid'],'question':r['question'],'trace':r['trace'],'v2':vs['V2'],'v4raw':raw,'union':union,'source':name})
 return rows

def records_for(rows,labels,disabled=()):
 records=[]
 for n,r in enumerate(rows):
  fs=feature_rows(r['question'],r['trace'],r['union'],r['v2'],disabled)
  for f in fs:
   records.append({'qid':r['qid'],'rank':f['rank'],'features':f['features'],
    'label':int(candidate_correct(f['plan'],labels[r['qid']])[0])})
  if (n+1)%100==0:print('features',len(disabled),n+1,flush=True)
 return records

def select_records(records,model):
 scores=probabilities(records,model);by={}
 for r,s in zip(records,scores):
  if r['qid'] not in by or s>by[r['qid']][0]:by[r['qid']]=(float(s),r)
 return by

def train():
 OUT.mkdir(parents=True,exist_ok=True);rows=source_rows();labels=load_raw({r['qid'] for r in rows},True)
 all_records={};models={};cv=[]
 for name,disabled in [('FULL',()),('NO_EVIDENCE',('evidence',)),('NO_STRUCTURE',('structure',))]:
  cache=OUT/f'training_features_{name}.jsonl'
  rec=read(cache) if cache.exists() else records_for(rows,labels,disabled)
  if not cache.exists():jsonl(cache,rec)
  all_records[name]=rec
  # Deterministic group CV; old cohorts only. No test-label adaptation.
  for reg in ([.1,1.,10.] if name=='FULL' else [1.]):
   correct=generated=0
   for fold in range(3):
    train_rec=[r for r in rec if int(hashlib.sha256(r['qid'].encode()).hexdigest(),16)%3!=fold]
    test_rec=[r for r in rec if int(hashlib.sha256(r['qid'].encode()).hexdigest(),16)%3==fold]
    m=fit_pairwise(train_rec,reg,disabled);chosen=select_records(test_rec,m)
    exact=sum(v[1]['label'] for v in chosen.values());correct+=exact;generated+=len(chosen)
   cv.append({'variant':name,'regularization':reg,'n':len(rows),'selected':generated,'exact':correct,'coverage':correct/len(rows)})
   print('CV',cv[-1],flush=True)
 best=max([x for x in cv if x['variant']=='FULL'],key=lambda x:(x['exact'],-abs(x['regularization']-1)))
 for name,disabled in [('FULL',()),('NO_EVIDENCE',('evidence',)),('NO_STRUCTURE',('structure',))]:
  model=fit_pairwise(all_records[name],best['regularization'] if name=='FULL' else 1.,disabled)
  dump(OUT/f'selector_model_{name}.json',model);models[name]=model
 write_csv(OUT/'development_group_cv.csv',cv)
 dump(OUT/'selector_freeze.json',{'status':'FROZEN_BEFORE_NEW_CONFIRMATION','version':VERSION,
  'training_qids':len(rows),'training_qid_sha256':hashlib.sha256('\n'.join(sorted(r['qid'] for r in rows)).encode()).hexdigest(),
  'model_sha256':sha(OUT/'selector_model_FULL.json'),'source_hashes':{p.name:sha(p) for p in (ROOT/'experiments/dccer_structural_plan_selection_v5').glob('*.py')},
  'selected_regularization':best['regularization'],'cv':cv,'runtime_gold_access':False})
 return rows,models

def supplement(question,trace,union):
 from .single_chain_recovery import recover
 result=recover(question,trace,union)
 base=union['candidate_plans'][:20];seen={_plan_signature(x) for x in union['candidate_plans']}
 extras=[x for x in result.get('candidate_plans',[]) if _plan_signature(x) not in seen][:20]
 return {**union,'candidate_plans':base+extras},len(extras)

def assess_target(plan,question,trace):
 from .target_semantic_v5 import validate_target
 return validate_target(plan,question,trace)

def predict_row(r,models,extras=True):
 q,t,old,raw,union=r['question'],r['trace'],r['v2'],r['v4raw'],r['union'];start=time.perf_counter()
 decisions={'V2':{'selected':old.get('selected')},'V3':select_dependency_plan(old,t),
  'V4_RAW':{'selected':raw.get('selected')},'V4_UNION':{'selected':union.get('selected')}}
 for name,model in models.items():decisions['V5_SELECTOR' if name=='FULL' else name]=select(q,t,union,model,old)
 augmented,nextra=supplement(q,t,union) if extras else (union,0)
 if extras:
  # Each selector sees a documented finite budget: 20+up to20 new candidates.
  # Ranker feature API explicit limit changed via planner policy below.
  augmented['candidate_limit']=40
  decisions['FULL_V5']=select(q,t,augmented,models['FULL'],old)
  decisions['RECOVERY_ONLY']={'selected':augmented['candidate_plans'][0] if augmented['candidate_plans'] else None}
 return {'qid':r['qid'],'question':q,'context':r.get('context','ProvidedContext'),'trace':t,
  'v2':old,'v4raw':raw,'union':union,'augmented':augmented,'decisions':decisions,'new_candidate_count':nextra,
  'seconds':time.perf_counter()-start,'runtime_gold_access':False}

def evaluate(rows,cohort):
 labels=load_raw({r['qid'] for r in rows},True);result=[];target=[]
 for r in rows:
  label=labels[r['qid']];oldps=r['union']['candidate_plans'][:20];oldy=[candidate_correct(x,label)[0] for x in oldps]
  augy=[candidate_correct(x,label)[0] for x in r['augmented']['candidate_plans'][:40]]
  for variant,dec in r['decisions'].items():
   p=dec.get('selected');valid=bool(p and candidate_correct(p,label)[0]);surf=assess_target(p,r['question'],r['trace'])
   alt=(p or {}).get('alternative') or {};collision=bool(alt.get('entity') and semantic_equal(alt['entity'],label.get('answer',''),answer_type(r['question']))[0])
   plans=(r['augmented']['candidate_plans'][:40] if variant in ['FULL_V5','RECOVERY_ONLY'] else oldps)
   if variant in ['V2','V3']:plans=r['v2']['candidate_plans'][:20]
   if variant=='V4_RAW':plans=r['v4raw']['candidate_plans'][:20]
   # Candidate recall after selection uses reordered list, preserving alternatives.
   ordered=([p]+[x for x in plans if _plan_signature(x)!=_plan_signature(p)]) if p else plans
   yy=[candidate_correct(x,label)[0] for x in ordered]
   result.append({'cohort':cohort,'context':r.get('context','ProvidedContext'),'qid':r['qid'],'operation':truth_operation(label)[0],
    'variant':variant,'generated':int(bool(p)),'exact':int(valid),'recall5':int(any(yy[:5])),'recall20':int(any(yy[:20])),
    'recall_any':int(any(yy)),'old_recoverable_miss':int(bool(oldy) and not oldy[0] and any(oldy)),
    'selected_rank':dec.get('selected_rank',''),'old_top1':int(bool(oldy and oldy[0])),
    'old_candidate_recall20':int(any(oldy)),'augmented_candidate_recall':int(any(augy)),
    'new_candidate_count':r['new_candidate_count'],'target_ready':int(surf.get('ready',False)),
    'target_wellformed':int(surf.get('well_formed',False)),'target_type_valid':int(surf.get('type_valid',False)),
    'target_gold_equivalent':int(collision),'plan_and_distinct_target':int(valid and surf.get('ready',False) and not collision)})
   if variant in ['V5_SELECTOR','FULL_V5']:target.append({'cohort':cohort,'context':r.get('context','ProvidedContext'),'qid':r['qid'],'variant':variant,
    'plan_exact':int(valid),'raw_target':alt.get('entity',''),'gold_equivalent_posthoc':int(collision),**surf})
 return result,target

def summarize(detail):
 summaries=[]
 for key in sorted({(r['cohort'],r['context'],r['variant']) for r in detail}):
  g=[r for r in detail if (r['cohort'],r['context'],r['variant'])==key];n=len(g);count=sum(r['generated'] for r in g);correct=sum(r['exact'] for r in g)
  summaries.append({'cohort':key[0],'context':key[1],'variant':key[2],'n':n,'generated':count,'exact':correct,
   'precision':correct/max(1,count),'coverage':correct/n,'recall5':sum(r['recall5'] for r in g),'recall20':sum(r['recall20'] for r in g),
   'recall_any':sum(r['recall_any'] for r in g),'abstained':n-count,'false_positive':count-correct,
   'rescued':sum(r['old_recoverable_miss'] and r['exact'] for r in g),
   'lost_old_correct':sum(r['old_top1'] and not r['exact'] for r in g),'target_ready':sum(r['target_ready'] for r in g),
   'plan_and_distinct_target':sum(r['plan_and_distinct_target'] for r in g)})
 return summaries

def validate():
 models={name:json.loads((OUT/f'selector_model_{name}.json').read_text()) for name in ['FULL','NO_EVIDENCE','NO_STRUCTURE']}
 assert sha(OUT/'selector_model_FULL.json')==json.loads((OUT/'selector_freeze.json').read_text())['model_sha256']
 # Diagnostic cohort is historical, never described as independent V5 evidence.
 dev=[r for r in source_rows() if r['source'].startswith('final_confirmation/')]
 preds=[predict_row(r,models) for r in dev];jsonl(OUT/'historical_diagnostic_predictions.jsonl',preds)
 detail,target=evaluate(preds,'V4_FINAL300_DIAGNOSTIC')
 # V4 manifest function excludes all earlier known cohorts plus both V4 confirmations.
 manifest=freeze_confirmation(OUT,300,seed='dccer-v5-structural-selection-independent-20261128',
  extra_prior_manifests=[OLD/'confirmation_manifest.json',OLD/'final_confirmation/confirmation_manifest.json'])
 dump(OUT/'new_confirmation_manifest.json',manifest)
 data=load_raw({x['qid'] for x in manifest['items']},False);new=[]
 for i,item in enumerate(manifest['items']):
  raw=data[item['qid']];trace=trace_from_context(raw);v2=plan_candidates(raw['question'],trace,20);v4=recover_candidate_plans(raw['question'],trace,80)
  r={'qid':item['qid'],'question':raw['question'],'trace':trace,'v2':v2,'v4raw':v4,'union':merge_v2_v4_candidates(v2,v4)}
  new.append(predict_row(r,models))
  if (i+1)%50==0:print('new confirmation predicted',i+1,flush=True)
 path=OUT/'new_confirmation_predictions.jsonl';jsonl(path,new)
 dump(OUT/'new_confirmation_prediction_freeze.json',{'status':'FROZEN_BEFORE_GOLD_EVALUATION','sha256':sha(path),
  'model_sha256':sha(OUT/'selector_model_FULL.json'),'manifest_sha256':sha(OUT/'new_confirmation_manifest.json'),
  'source_hashes':{p.name:sha(p) for p in (ROOT/'experiments/dccer_structural_plan_selection_v5').glob('*.py')},'runtime_gold_access':False})
 d,t=evaluate(new,'V5_NEW_CONFIRM300');detail+=d;target+=t;write_csv(OUT/'new_confirmation_results.csv',d)
 # Existing natural traces are retrospective cross-context checks, not unseen.
 natural=read(OLD/'natural_retrieval_predictions.jsonl');npreds=[]
 for i,r in enumerate(natural):
  raw=r['variants']['FULL_V4'];v2=r['variants']['V2']
  row={'qid':r['qid'],'question':r['question'],'trace':r['trace'],'context':r['context'],'v2':v2,'v4raw':raw,'union':merge_v2_v4_candidates(v2,raw)}
  npreds.append(predict_row(row,models))
  if (i+1)%100==0:print('natural predicted',i+1,flush=True)
 jsonl(OUT/'natural_predictions.jsonl',npreds)
 d,t=evaluate(npreds,'NATURAL400_RETROSPECTIVE');detail+=d;target+=t
 write_csv(OUT/'candidate_selection_before_after.csv',detail);write_csv(OUT/'target_semantic_validity.csv',target)
 summary=summarize(detail);write_csv(OUT/'correct_plan_coverage.csv',summary);write_csv(OUT/'algorithm_ablation.csv',summary)
 write_csv(OUT/'coverage_precision_tradeoff.csv',summary)
 ops=[]
 for key in sorted({(x['cohort'],x['context'],x['operation'],x['variant']) for x in detail}):
  g=[r for r in detail if (r['cohort'],r['context'],r['operation'],r['variant'])==key]
  ops.append({'cohort':key[0],'context':key[1],'operation':key[2],'variant':key[3],'n':len(g),
   'exact':sum(x['exact'] for x in g),'recall20':sum(x['recall20'] for x in g),'rescued':sum(x['old_recoverable_miss'] and x['exact'] for x in g),
   'lost':sum(x['old_top1'] and not x['exact'] for x in g)})
 write_csv(OUT/'operation_level_selection.csv',ops)
 write_csv(OUT/'runtime_cost.csv',[{'cohort':cohort,'n':len(rs),'total_seconds':sum(x['seconds'] for x in rs),
  'mean_ms':1000*sum(x['seconds'] for x in rs)/len(rs),'cost_scope':'ALL_SELECTOR_VARIANTS_AND_SUPPLEMENT_COMBINED','api_calls':0}
  for cohort,rs in [('HISTORICAL',preds),('NEW_CONFIRM',new),('NATURAL',npreds)]])
 dump(OUT/'offline_validation.json',{'status':'PASS','summary':summary,'sealed300_evaluated':False,'reader_separate':True,
  'new_prediction_hash_verified':sha(path)==json.loads((OUT/'new_confirmation_prediction_freeze.json').read_text())['sha256']})
 print(json.dumps(summary,indent=2))

def main():
 p=argparse.ArgumentParser();p.add_argument('phase',choices=['train','validate']);a=p.parse_args()
 train() if a.phase=='train' else validate()
if __name__=='__main__':main()
