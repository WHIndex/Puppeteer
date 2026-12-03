#!/usr/bin/env python3
"""Train a lightweight Gold-blind-at-runtime candidate ranker and validate it."""
from __future__ import annotations
import argparse,csv,hashlib,json
from collections import defaultdict
from pathlib import Path
import numpy as np
from sklearn.feature_extraction import DictVectorizer
from sklearn.linear_model import LogisticRegression
from experiments.dccer_dependency_selection_v3.dependency_selector_v3 import audit_candidate
from experiments.dccer_generalized_dependency_planning.run_experiment import candidate_correct,load_raw,dense_trace
from experiments.dccer_typed_dependency_planning.run_experiment import trace_from_context

ROOT=Path(__file__).resolve().parents[2]
GENERAL=ROOT/'runs/20261127_230235_dccer_generalized_dependency_planning'

def read_jsonl(path):return [json.loads(x) for x in Path(path).read_text().splitlines() if x]
def write_csv(path,rows):
 fields=list(dict.fromkeys(k for r in rows for k in r)) or ['status']
 with Path(path).open('w',encoding='utf-8',newline='') as f:
  w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader();w.writerows(rows)
def feature(plan,audit,rank,candidate_count):
 anchors=plan.get('anchors',[]);edges=[e for b in plan.get('branches',[]) for e in b.get('edges',[])]
 op=plan.get('operation') or {};alt=plan.get('alternative') or {};continuity=audit.get('continuity',{});source=audit.get('source',{})
 return {'rank':rank,'inverse_rank':1/rank,'candidate_count':candidate_count,'raw_score':audit['raw_plan_score'],
  'edge_count':audit['edge_count'],'branch_count':len(plan.get('branches',[])),'anchor_count':len(anchors),
  'anchor_exact_fraction':sum(bool(x.get('exact')) for x in anchors)/max(1,len(anchors)),
  'source_score':source.get('score',0),'source_min':source.get('minimum_confidence',0),'source_missing':source.get('missing',0),
  'continuity_score':continuity.get('score',0),'continuity_conflicts':len(continuity.get('conflicts',[])),
  'continuity_uncertain':len(continuity.get('uncertain',[])),'direction_conflicts':len(continuity.get('direction_conflicts',[])),
  'relation_valid':int(audit.get('relation',{}).get('valid',False)),'duplicate_valid':int(audit.get('duplicate',{}).get('valid',False)),
  'retrieval_quality':audit.get('retrieval_quality',0),'hard_valid':int(audit['hard_valid']),
  'operation='+op.get('kind',''):1,'operator='+op.get('operator',''):1,'mode='+op.get('mode',''):1,
  'output_type='+op.get('output_type',''):1,'tier='+plan.get('confidence_tier',''):1,
  'source='+plan.get('candidate_source',''):1,'alternative='+alt.get('construction',''):1,
  'relations='+'|'.join(','.join(b.get('relations',[])) for b in plan.get('branches',[])):1,
  'edge_conf_mean':sum(float(e.get('confidence',0)) for e in edges)/max(1,len(edges))}

def candidate_records(rows,labels):
 output=[]
 for row in rows:
  plans=row['planner']['candidate_plans'];trace=row['trace']
  for rank,plan in enumerate(plans,1):
   audit=audit_candidate(plan,trace);correct=candidate_correct(plan,labels[row['qid']])[0]
   output.append({'qid':row['qid'],'rank':rank,'plan':plan,'audit':audit,'features':feature(plan,audit,rank,len(plans)),'label':int(correct)})
 return output

def fit(records):
 vec=DictVectorizer(sparse=True);X=vec.fit_transform([r['features'] for r in records]);y=np.asarray([r['label'] for r in records])
 model=LogisticRegression(max_iter=3000,class_weight='balanced',C=1.0,solver='liblinear',random_state=20261128);model.fit(X,y);return vec,model
def select(records,probabilities,threshold=0.5):
 by=defaultdict(list)
 for row,prob in zip(records,probabilities):
  if row['audit']['hard_valid']:by[row['qid']].append((float(prob),row))
 selected={}
 for qid,values in by.items():
  values.sort(key=lambda x:(x[0],-x[1]['rank']),reverse=True)
  if values[0][0]>=threshold:selected[qid]=(values[0][0],values[0][1])
 return selected
def summarize(name,qids,selected,old_exact,recall):
 exact=sum(selected.get(q,(0,{'label':0}))[1]['label'] for q in qids);accepted=len(selected);old=sum(old_exact[q] for q in qids)
 return {'cohort':name,'n':len(qids),'old_exact_top1':old,'candidate_recall':sum(recall[q] for q in qids),
  'ranker_selected':accepted,'ranker_exact':exact,'exact_gain':exact-old,'precision':round(exact/max(1,accepted),6),'abstain':len(qids)-accepted}

def external_rows(context):
 raw=read_jsonl(GENERAL/'generalized_predictions.jsonl');rows=[x for x in raw if x.get('cohort')=='NATURAL_CONFIRM400B' and x.get('context')==context]
 qids={x['qid'] for x in rows};runtime=load_raw(qids,labels=False);output=[]
 for row in rows:
  if context=='ProvidedContext':trace=trace_from_context(runtime[row['qid']])
  else:
   path=GENERAL/'dense_traces/IndependentDense'/f"{row['qid']}.json"
   if not path.exists():path=GENERAL/'iteration_v2_confirm/dense_traces/IndependentDense'/f"{row['qid']}.json"
   trace=dense_trace(path)
  output.append({'qid':row['qid'],'trace':trace,'planner':row['GeneralizedDependencyPlanning']})
 return output

def main():
 parser=argparse.ArgumentParser();parser.add_argument('--out',type=Path,required=True);args=parser.parse_args();out=args.out.resolve()
 dev=read_jsonl(out/'fresh_development_predictions.jsonl');labels=load_raw({x['qid'] for x in dev},labels=True);records=candidate_records(dev,labels)
 byqid=defaultdict(list)
 for r in records:byqid[r['qid']].append(r)
 qids=sorted(x['qid'] for x in dev);old={q:(byqid[q][0]['label'] if byqid[q] else 0) for q in qids};recall={q:int(any(x['label'] for x in byqid[q])) for q in qids}
 cv_prob={};fold_rows=[]
 for fold in range(5):
  valid={q for q in qids if int(hashlib.sha256(q.encode()).hexdigest(),16)%5==fold};train=[r for r in records if r['qid'] not in valid];test=[r for r in records if r['qid'] in valid]
  vec,model=fit(train);probs=model.predict_proba(vec.transform([r['features'] for r in test]))[:,1]
  chosen=select(test,probs,.5);fold_rows.append(summarize(f'FRESH_DEV_FOLD{fold}',sorted(valid),chosen,old,recall))
  for r,p in zip(test,probs):cv_prob[(r['qid'],r['rank'])]=float(p)
 cv_probs=[cv_prob[(r['qid'],r['rank'])] for r in records];cv_selected=select(records,cv_probs,.5);summary=[summarize('FRESH_DEV300_GROUP_CV',qids,cv_selected,old,recall)]+fold_rows
 vec,model=fit(records)
 model_json={'version':'dccer-dependency-ranker-v3-20261128','training_qids':len(qids),'feature_names':list(vec.get_feature_names_out()),
  'coefficients':model.coef_[0].tolist(),'intercept':float(model.intercept_[0]),'threshold':.5,
  'runtime_gold_access':False,'training_uses_gold_plan_labels':True}
 (out/'selector_model_v3.json').write_text(json.dumps(model_json,ensure_ascii=False,indent=2)+'\n')
 for context in ('ProvidedContext','GlobalDense'):
  ext=external_rows(context);extlabels=load_raw({x['qid'] for x in ext},labels=True);extrec=candidate_records(ext,extlabels);group=defaultdict(list)
  for r in extrec:group[r['qid']].append(r)
  eqids=sorted(x['qid'] for x in ext);eold={q:(group[q][0]['label'] if group[q] else 0) for q in eqids};erecall={q:int(any(x['label'] for x in group[q])) for q in eqids}
  probs=model.predict_proba(vec.transform([r['features'] for r in extrec]))[:,1];chosen=select(extrec,probs,.5)
  summary.append(summarize('NATURAL400_'+context,eqids,chosen,eold,erecall))
 write_csv(out/'learned_ranker_validation.csv',summary)
 write_csv(out/'learned_ranker_cv_predictions.csv',[{'qid':r['qid'],'rank':r['rank'],'probability':cv_prob[(r['qid'],r['rank'])],
  'hard_valid':int(r['audit']['hard_valid']),'exact':r['label'],'selected':int(r['qid'] in cv_selected and cv_selected[r['qid']][1]['rank']==r['rank'])} for r in records])
 print(json.dumps(summary,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
