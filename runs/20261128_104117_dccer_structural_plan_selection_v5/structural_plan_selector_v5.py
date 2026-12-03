"""Source verified, query-conditional pairwise plan preference model.

Runtime accepts no labels/QID. Supervision is limited to old development
components; comparison pairs are formed within questions, preventing questions
with many candidates from dominating the objective. All candidates remain
available and no probability threshold is used to induce abstention.
"""
from __future__ import annotations
import math,re
import numpy as np
from experiments.native_v2_provenance_dependency.algorithm import norm
from experiments.dccer_evidence_dependency_recovery_v4.query_conditioned_evidence_recovery import _plan_signature
from .plan_evidence_verifier import inspect_plan

VERSION='dccer-structural-selection-v5-20261128'

def feature_rows(question,trace,planner,v2=None,disabled=()):
 plans=planner.get('candidate_plans',[])[:int(planner.get('candidate_limit',20))]
 reference={_plan_signature(p):i+1 for i,p in enumerate((v2 or {}).get('candidate_plans',[])[:20])}
 rows=[]
 for rank,p in enumerate(plans,1):
  audit=inspect_plan(question,p,trace);f=dict(audit['features']);op=p['operation']['kind']
  if 'evidence' in disabled:
   f={k:v for k,v in f.items() if not any(x in k.lower() for x in ['source','support','span','country','date_role','entail','title','literal'])}
  if 'structure' in disabled:
   f={k:v for k,v in f.items() if not any(x in k.lower() for x in ['operation','terminal','anchor','binding','continu','direction','duplicate','arity','query','structur','identity'])}
  edges=[e for b in p.get('branches',[]) for e in b.get('edges',[])]
  oldrank=reference.get(_plan_signature(p),0)
  f.update({'original_inverse_rank':1/rank,'v2_inverse_rank':1/oldrank if oldrank else 0,
   'v2_agreement':int(oldrank>0),'v2_top1':int(oldrank==1),'raw_score':float(p.get('score',0)),
   'n_edges':len(edges),'n_branches':len(p.get('branches',[])),
   'mean_object_words':sum(len(e.get('object','').split()) for e in edges)/max(1,len(edges)),
   'max_object_words':max([len(e.get('object','').split()) for e in edges] or [0]),
   'operation='+op:1,'mode='+p['operation'].get('mode',''):1})
  for b in p.get('branches',[]):
   f['relations='+','.join(b.get('relations',[]))]=1
  # Shared parameters plus explicit type interactions, not three unrelated models.
  for k,v in list(f.items()):
   if '=' not in k:f[op+'::'+k]=v
  rows.append({'features':f,'audit':audit,'rank':rank,'plan':p})
 return rows

def vectorize(rows,names=None):
 if names is None:names=sorted({k for row in rows for k in row['features']})
 X=np.array([[float(row['features'].get(k,0)) for k in names] for row in rows],dtype=float)
 return X,names

def fit_pairwise(records,regularization=1.0,disabled=()):
 X,names=vectorize(records);scale=np.maximum(np.std(X,axis=0),.1);X=X/scale
 groups={}
 for i,r in enumerate(records):groups.setdefault(r['qid'],[]).append(i)
 differences=[];weights=[]
 for inds in groups.values():
  pos=[i for i in inds if records[i]['label']];neg=[i for i in inds if not records[i]['label']]
  if not pos or not neg:continue
  pairs=[(a,b) for a in pos for b in neg]
  for a,b in pairs:
   differences.append(X[a]-X[b]);weights.append(1/len(pairs))
 if not differences:raise ValueError('no within-question positive/negative pairs')
 D=np.asarray(differences);weights=np.asarray(weights);weights/=sum(weights)
 # Newton updates solve regularized pairwise logistic preference; constant
 # question covariates cancel, so the fit targets actual plan distinctions.
 w=np.zeros(len(names));reg=regularization/len(groups)
 for iteration in range(35):
  z=np.clip(D@w,-35,35);p=1/(1+np.exp(z))
  gradient=-(D.T@(weights*p))+reg*w
  hessian=(D.T*(weights*p*(1-p)))@D+reg*np.eye(len(w))
  step=np.linalg.solve(hessian,gradient);w-=step
  if np.max(np.abs(step))<1e-6:break
 return {'version':VERSION,'feature_names':names,'scale':scale.tolist(),'coefficients':w.tolist(),
  'regularization':regularization,'pair_count':len(D),'training_questions':len(groups),
  'training_uses_gold_plan_labels':True,'runtime_gold_access':False,'iterations':iteration+1,
  'candidate_limit':20,'disabled_features':list(disabled),'abstention_threshold':None}

def probabilities(records,model):
 if not records:return np.asarray([])
 X,_=vectorize(records,model['feature_names']);return (X/np.asarray(model['scale']))@np.asarray(model['coefficients'])

def select(question,trace,planner,model,v2=None):
 rows=feature_rows(question,trace,planner,v2,model.get('disabled_features',()))
 if not rows:return {'selected':None,'selected_rank':None,'candidate_scores':[],'runtime_gold_access':False}
 scores=probabilities(rows,model);i=int(np.argmax(scores))
 return {'selected':rows[i]['plan'],'selected_rank':i+1,'score':float(scores[i]),
  'candidate_scores':[float(x) for x in scores],'runtime_gold_access':False,
  'evidence_audit':rows[i]['audit'],'version':VERSION}
